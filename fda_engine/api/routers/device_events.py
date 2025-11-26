"""
Device Events Router
Endpoints for querying FDA device event reports
"""

from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
import io
import csv
import json

from fda_engine.api.schemas import (
    DeviceEventQuery,
    DeviceEventsResponse,
    DeviceEventStats,
)

router = APIRouter()


def get_db_engine():
    """Get database engine from app state"""
    from fda_engine.api.main import state
    return state.get("db_engine")


def get_config():
    """Get config from app state"""
    from fda_engine.api.main import state
    return state.get("config")


@router.get("/device-events", response_model=DeviceEventsResponse)
async def query_device_events(
    event_type: str | None = Query(None, description="Event type filter"),
    date_received_start: str | None = Query(None, description="Start date (YYYYMMDD) - uses partition pruning"),
    date_received_end: str | None = Query(None, description="End date (YYYYMMDD) - uses partition pruning"),
    year_month: str | None = Query(None, description="Filter by specific month (YYYYMM) for fastest queries with monthly partitions"),
    year_quarter: str | None = Query(None, description="Filter by quarter (e.g., 2025Q3) for fastest queries with quarterly partitions"),
    event_location: str | None = Query(None, description="Event location filter"),
    manufacturer_name: str | None = Query(None, description="Manufacturer name (partial match)"),
    device_name: str | None = Query(None, description="Device name (partial match)"),
    report_number: str | None = Query(None, description="Specific report number"),
    limit: int = Query(100, ge=1, le=10000, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Results offset"),
):
    """
    Query device event reports - DIRECTLY FROM PARQUET
    
    Optimized for large datasets (10 years+):
    - Queries Parquet files directly (zero-copy)
    - Predicate pushdown for fast filtering
    - Column pruning for efficiency
    - No data loading required
    
    Supports filtering by event type, date range, location, manufacturer, and device.
    Returns paginated results with total count.
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Build WHERE clause
    conditions = []
    
    if event_type:
        conditions.append(f"event_type = '{event_type}'")
    
    if date_received_start:
        conditions.append(f"date_received >= '{date_received_start}'")
    
    if date_received_end:
        conditions.append(f"date_received <= '{date_received_end}'")
    
    if event_location:
        conditions.append(f"event_location LIKE '%{event_location}%'")
    
    if manufacturer_name:
        conditions.append(f"manufacturer_name LIKE '%{manufacturer_name}%'")
    
    if device_name:
        conditions.append(f"device_name LIKE '%{device_name}%'")
    
    if report_number:
        conditions.append(f"report_number = '{report_number}'")
    
    # Support both monthly and quarterly partitioning
    if year_month:
        conditions.append(f"year_month = '{year_month}'")
    
    if year_quarter:
        conditions.append(f"year_quarter = '{year_quarter}'")
    
    where_clause = " AND ".join(conditions) if conditions else "1=1"
    
    # Get parquet path from config (supports both single file and partitioned)
    config = get_config()
    if not config:
        raise HTTPException(status_code=503, detail="Configuration not available")
    
    # Use config pattern for partitioned data: data/parquet/fda_data/**/*.parquet
    parquet_path = f"{config.storage.parquet_path}/fda_data/{config.storage.parquet_pattern}"
    
    # Get total count (efficient with predicate pushdown)
    count_query = f"""
        SELECT COUNT(*) 
        FROM read_parquet('{parquet_path}', union_by_name=true)
        WHERE {where_clause}
    """
    total = engine.execute_query(count_query).fetchone()[0]
    
    # Get results (reads only needed columns and rows)
    query = f"""
        SELECT *
        FROM read_parquet('{parquet_path}', union_by_name=true)
        WHERE {where_clause}
        ORDER BY date_received DESC
        LIMIT {limit}
        OFFSET {offset}
    """
    
    result = engine.execute_query(query).fetchall()
    columns = [desc[0] for desc in engine.execute_query(query).description]
    
    # Convert to list of dicts
    results = [dict(zip(columns, row)) for row in result]
    
    page = (offset // limit) + 1
    total_pages = (total + limit - 1) // limit  # Ceiling division
    has_next = page < total_pages
    has_previous = page > 1
    
    response = DeviceEventsResponse(
        total=total,
        page=page,
        page_size=limit,
        results=results,
    )
    
    # Add pagination metadata as custom headers
    from fastapi import Response
    from starlette.responses import JSONResponse
    return JSONResponse(
        content=response.model_dump(),
        headers={
            "X-Total-Count": str(total),
            "X-Total-Pages": str(total_pages),
            "X-Current-Page": str(page),
            "X-Has-Next": str(has_next).lower(),
            "X-Has-Previous": str(has_previous).lower(),
        }
    )


@router.get("/device-events/stats", response_model=DeviceEventStats)
async def get_device_event_stats(
    use_cache: bool = Query(True, description="Use cached results if available"),
):
    """
    Get device event statistics - DIRECTLY FROM PARQUET
    
    Efficient aggregation over large datasets using DuckDB's parallel processing.
    Returns aggregated statistics including:
    - Total report count
    - Event type distribution
    - Top manufacturers
    - Top locations
    - Recent reports
    - Date range
    
    **Caching:** Results are cached for 5 minutes by default. Set use_cache=false to force refresh.
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Get parquet path from config
    config = get_config()
    if not config:
        raise HTTPException(status_code=503, detail="Configuration not available")
    
    parquet_path = f"{config.storage.parquet_path}/fda_data/{config.storage.parquet_pattern}"
    
    try:
        # Total reports - fast count from Parquet metadata
        total = engine.execute_query(
            f"SELECT COUNT(*) FROM read_parquet('{parquet_path}', union_by_name=true)"
        ).fetchone()[0]
        
        # Event types
        event_types_result = engine.execute_query(f"""
            SELECT event_type, COUNT(*) as count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE event_type IS NOT NULL
            GROUP BY event_type
            ORDER BY count DESC
        """).fetchall()
        event_types = {row[0]: row[1] for row in event_types_result}
        
        # Top manufacturers
        manufacturers_result = engine.execute_query(f"""
            SELECT manufacturer_name, COUNT(*) as count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE manufacturer_name IS NOT NULL AND manufacturer_name != ''
            GROUP BY manufacturer_name
            ORDER BY count DESC
            LIMIT 10
        """).fetchall()
        top_manufacturers = [{"name": row[0], "count": row[1]} for row in manufacturers_result]
        
        # Top locations
        locations_result = engine.execute_query(f"""
            SELECT 
                CASE WHEN event_location IS NULL OR event_location = '' 
                     THEN 'Not Specified' 
                     ELSE event_location 
                END as location,
                COUNT(*) as count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            GROUP BY location
            ORDER BY count DESC
            LIMIT 10
        """).fetchall()
        top_locations = [{"location": row[0], "count": row[1]} for row in locations_result]
        
        # Recent reports
        recent_result = engine.execute_query(f"""
            SELECT date_received, COUNT(*) as count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE date_received IS NOT NULL
            GROUP BY date_received
            ORDER BY date_received DESC
            LIMIT 10
        """).fetchall()
        recent_reports = [{"date": row[0], "count": row[1]} for row in recent_result]
        
        # Date range
        date_range_result = engine.execute_query(f"""
            SELECT MIN(date_received), MAX(date_received)
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE date_received IS NOT NULL
        """).fetchone()
        date_range = {
            "min": date_range_result[0] if date_range_result else None,
            "max": date_range_result[1] if date_range_result else None,
        }
        
        return DeviceEventStats(
            total_reports=total,
            event_types=event_types,
            top_manufacturers=top_manufacturers,
            top_locations=top_locations,
            recent_reports=recent_reports,
            date_range=date_range,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating stats: {str(e)}")


@router.get("/device-events/export")
async def export_device_events(
    format: str = Query("csv", description="Export format: csv, json"),
    event_type: str | None = Query(None, description="Event type filter"),
    date_received_start: str | None = Query(None, description="Start date"),
    date_received_end: str | None = Query(None, description="End date"),
    limit: int = Query(10000, ge=1, le=100000, description="Maximum records"),
):
    """
    Export device events to CSV or JSON
    
    Downloads filtered device events in the specified format.
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Get parquet path from config
    config = get_config()
    if not config:
        raise HTTPException(status_code=503, detail="Configuration not available")
    
    parquet_path = f"{config.storage.parquet_path}/fda_data/{config.storage.parquet_pattern}"
    
    # Build WHERE clause
    conditions = []
    if event_type:
        conditions.append(f"event_type = '{event_type}'")
    if date_received_start:
        conditions.append(f"date_received >= '{date_received_start}'")
    if date_received_end:
        conditions.append(f"date_received <= '{date_received_end}'")
    
    where_clause = " AND ".join(conditions) if conditions else "1=1"
    
    # Direct Parquet export - efficient for large datasets
    query = f"""
        SELECT *
        FROM read_parquet('{parquet_path}', union_by_name=true)
        WHERE {where_clause}
        LIMIT {limit}
    """
    
    result = engine.execute_query(query).fetchall()
    columns = [desc[0] for desc in engine.execute_query(query).description]
    
    if format == "csv":
        # CSV export
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(columns)
        writer.writerows(result)
        
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=device_events.csv"},
        )
    elif format == "json":
        # JSON export
        results = [dict(zip(columns, row)) for row in result]
        
        return StreamingResponse(
            iter([json.dumps(results, indent=2)]),
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=device_events.json"},
        )
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported format: {format}")
