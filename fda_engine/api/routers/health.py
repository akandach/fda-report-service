"""
Health Check Router
"""

from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, HTTPException, Depends

from fda_engine.api.schemas import HealthStatus, TableInfo

router = APIRouter()


def get_db_engine():
    """Get database engine from app state"""
    from fda_engine.api.main import state
    return state.get("db_engine")


def get_config():
    """Get configuration from app state"""
    from fda_engine.api.main import state
    return state.get("config")


@router.get("/health", response_model=HealthStatus)
async def health_check():
    """
    Check API health status
    
    Returns database connection status, configuration status, and basic metrics.
    """
    engine = get_db_engine()
    config = get_config()
    
    if not engine:
        return HealthStatus(
            status="degraded",
            database_connected=False,
            database_path=None,
            total_tables=0,
            config_loaded=config is not None,
            timestamp=datetime.utcnow(),
        )
    
    try:
        # Get table count
        result = engine.execute_query(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchone()
        table_count = result[0] if result else 0
        
        return HealthStatus(
            status="healthy",
            database_connected=True,
            database_path=str(engine.database_path),
            total_tables=table_count,
            config_loaded=config is not None,
            timestamp=datetime.utcnow(),
        )
    except Exception as e:
        return HealthStatus(
            status="unhealthy",
            database_connected=False,
            database_path=str(engine.database_path) if engine else None,
            total_tables=0,
            config_loaded=config is not None,
            timestamp=datetime.utcnow(),
        )


@router.get("/tables", response_model=list[TableInfo])
async def list_tables():
    """
    List all available tables
    
    Returns information about all tables in the database including row counts.
    """
    engine = get_db_engine()
    
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    try:
        # Get all tables
        result = engine.execute_query("""
            SELECT 
                table_name,
                (SELECT COUNT(*) FROM identifier(table_name)) as row_count
            FROM information_schema.tables 
            WHERE table_schema = 'main'
            ORDER BY table_name
        """).fetchall()
        
        tables = []
        for row in result:
            table_name = row[0]
            row_count = row[1]
            
            # Get column count
            col_result = engine.execute_query(
                f"SELECT COUNT(*) FROM information_schema.columns WHERE table_name = '{table_name}'"
            ).fetchone()
            col_count = col_result[0] if col_result else 0
            
            tables.append(
                TableInfo(
                    name=table_name,
                    row_count=row_count,
                    columns=col_count,
                )
            )
        
        return tables
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching tables: {str(e)}")
