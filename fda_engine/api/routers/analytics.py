"""
Analytics Router - FAERS Drug-Event Signal Detection
Implements SQL queries for analyzing drug-event reports
"""

from datetime import datetime
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, Query

from fda_engine.api.schemas import (
    DrugReportCount,
    ReactionSignal,
    SignalDetectionResponse,
    DrugReactionDetail,
    DrugReactionsResponse,
)

router = APIRouter()


def get_db_engine():
    """Get database engine from app state"""
    from fda_engine.api.main import state
    return state.get("db_engine")


@router.get("/analytics/total-reports")
async def get_total_safety_reports():
    """
    Get total count of safety reports
    
    Equivalent to:
    ```sql
    SELECT COUNT(DISTINCT safetyreportid) FROM jsuitefaers.casedetails1;
    ```
    
    Note: This endpoint assumes you have FAERS data loaded.
    For device events, use /device-events/stats instead.
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Check if FAERS tables exist
    tables_result = engine.execute_query("""
        SELECT COUNT(*) 
        FROM information_schema.tables 
        WHERE table_name IN ('casedetails', 'drug', 'reaction')
    """).fetchone()
    
    if tables_result[0] == 0:
        # Fallback to device_events if FAERS not loaded
        count = engine.execute_query(
            "SELECT COUNT(DISTINCT report_number) FROM device_events"
        ).fetchone()[0]
        
        return {
            "total_safety_reports": count,
            "source": "device_events",
            "note": "FAERS tables not found. Showing device event count instead.",
        }
    
    # Query FAERS casedetails
    try:
        count = engine.execute_query(
            "SELECT COUNT(DISTINCT safetyreportid) FROM casedetails"
        ).fetchone()[0]
        
        return {
            "total_safety_reports": count,
            "source": "faers_casedetails",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error querying FAERS data: {str(e)}")


@router.get("/analytics/drug-reports", response_model=DrugReportCount)
async def get_drug_reports(
    medicinal_product: str = Query(..., description="Drug/medicinal product name"),
    case_sensitive: bool = Query(False, description="Case-sensitive search"),
):
    """
    Get report count for a specific drug
    
    Equivalent to:
    ```sql
    SELECT COUNT(DISTINCT safetyreportid)
    FROM jsuitefaers.drug
    WHERE LOWER(medicinalproduct) = LOWER(?);
    ```
    
    Returns the number of safety reports associated with the specified drug.
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Check if drug table exists
    table_check = engine.execute_query("""
        SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'drug'
    """).fetchone()
    
    if table_check[0] == 0:
        raise HTTPException(
            status_code=404,
            detail="FAERS 'drug' table not found. Please load FAERS data first.",
        )
    
    try:
        # Build query based on case sensitivity
        if case_sensitive:
            query = f"""
                SELECT COUNT(DISTINCT safetyreportid)
                FROM drug
                WHERE medicinalproduct = '{medicinal_product}'
            """
        else:
            query = f"""
                SELECT COUNT(DISTINCT safetyreportid)
                FROM drug
                WHERE LOWER(medicinalproduct) = LOWER('{medicinal_product}')
            """
        
        count = engine.execute_query(query).fetchone()[0]
        
        # Get total report count
        total_query = "SELECT COUNT(*) FROM drug WHERE medicinalproduct = ?"
        if case_sensitive:
            total_result = engine.execute_query(
                f"SELECT COUNT(*) FROM drug WHERE medicinalproduct = '{medicinal_product}'"
            ).fetchone()
        else:
            total_result = engine.execute_query(
                f"SELECT COUNT(*) FROM drug WHERE LOWER(medicinalproduct) = LOWER('{medicinal_product}')"
            ).fetchone()
        
        total_records = total_result[0]
        
        return DrugReportCount(
            medicinal_product=medicinal_product,
            total_reports=total_records,
            unique_safety_reports=count,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error querying drug data: {str(e)}")


@router.get("/analytics/signal-detection", response_model=SignalDetectionResponse)
async def detect_drug_signals(
    medicinal_product: str = Query(..., description="Drug name to analyze"),
    min_report_count: int = Query(3, ge=1, description="Minimum report count threshold"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum signals to return"),
):
    """
    Detect adverse event signals for a specific drug
    
    Analyzes drug-reaction associations and identifies potential safety signals.
    
    Returns:
    - Drug name
    - Total reports
    - Unique reactions
    - List of reactions with counts and percentages
    
    Reactions are sorted by report count (descending).
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Check if required tables exist
    table_check = engine.execute_query("""
        SELECT COUNT(*) 
        FROM information_schema.tables 
        WHERE table_name IN ('drug', 'reaction')
    """).fetchone()
    
    if table_check[0] < 2:
        raise HTTPException(
            status_code=404,
            detail="FAERS tables not found. Please load FAERS data (drug and reaction tables).",
        )
    
    try:
        # Get total reports for this drug
        total_reports = engine.execute_query(f"""
            SELECT COUNT(DISTINCT safetyreportid)
            FROM drug
            WHERE LOWER(medicinalproduct) = LOWER('{medicinal_product}')
        """).fetchone()[0]
        
        if total_reports == 0:
            raise HTTPException(
                status_code=404,
                detail=f"No reports found for drug: {medicinal_product}",
            )
        
        # Get reaction signals
        query = f"""
            SELECT 
                r.reactionmeddrapt as reaction_term,
                COUNT(*) as report_count,
                ROUND(COUNT(*) * 100.0 / {total_reports}, 2) as percentage
            FROM drug d
            JOIN reaction r ON d.safetyreportid = r.safetyreportid
            WHERE LOWER(d.medicinalproduct) = LOWER('{medicinal_product}')
                AND r.reactionmeddrapt IS NOT NULL
            GROUP BY r.reactionmeddrapt
            HAVING COUNT(*) >= {min_report_count}
            ORDER BY report_count DESC
            LIMIT {limit}
        """
        
        results = engine.execute_query(query).fetchall()
        
        signals = [
            ReactionSignal(
                reaction_term=row[0],
                report_count=row[1],
                percentage=row[2],
            )
            for row in results
        ]
        
        return SignalDetectionResponse(
            medicinal_product=medicinal_product,
            total_reports=total_reports,
            unique_reactions=len(signals),
            signals=signals,
            analysis_timestamp=datetime.utcnow(),
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error detecting signals: {str(e)}")


@router.get("/analytics/drug-reactions", response_model=DrugReactionsResponse)
async def get_drug_reactions(
    medicinal_product: str = Query(..., description="Drug name"),
    reaction_term: str | None = Query(None, description="Specific reaction to filter"),
    limit: int = Query(100, ge=1, le=10000, description="Maximum results"),
):
    """
    Get detailed drug-reaction records
    
    Returns individual safety reports showing:
    - Safety report ID
    - Drug name
    - Reaction term
    - Serious flag
    - Outcome
    - Report date
    
    Optionally filter by specific reaction term.
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Check tables
    table_check = engine.execute_query("""
        SELECT COUNT(*) 
        FROM information_schema.tables 
        WHERE table_name IN ('drug', 'reaction')
    """).fetchone()
    
    if table_check[0] < 2:
        raise HTTPException(
            status_code=404,
            detail="FAERS tables not found.",
        )
    
    try:
        # Build query
        reaction_filter = ""
        if reaction_term:
            reaction_filter = f"AND LOWER(r.reactionmeddrapt) = LOWER('{reaction_term}')"
        
        query = f"""
            SELECT 
                d.safetyreportid,
                d.medicinalproduct,
                r.reactionmeddrapt as reaction_term,
                r.reactionoutcome as outcome
            FROM drug d
            JOIN reaction r ON d.safetyreportid = r.safetyreportid
            WHERE LOWER(d.medicinalproduct) = LOWER('{medicinal_product}')
                {reaction_filter}
            LIMIT {limit}
        """
        
        results = engine.execute_query(query).fetchall()
        
        # Get total count
        count_query = f"""
            SELECT COUNT(*)
            FROM drug d
            JOIN reaction r ON d.safetyreportid = r.safetyreportid
            WHERE LOWER(d.medicinalproduct) = LOWER('{medicinal_product}')
                {reaction_filter}
        """
        total = engine.execute_query(count_query).fetchone()[0]
        
        details = [
            DrugReactionDetail(
                safety_report_id=row[0],
                medicinal_product=row[1],
                reaction_term=row[2],
                outcome=row[3],
            )
            for row in results
        ]
        
        return DrugReactionsResponse(
            total=total,
            medicinal_product=medicinal_product,
            reaction_term=reaction_term,
            results=details,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching reactions: {str(e)}")


@router.post("/analytics/custom-query")
async def execute_custom_query(
    query: str = Query(..., description="SQL query to execute"),
    limit: int = Query(1000, ge=1, le=10000, description="Row limit"),
):
    """
    Execute a custom SQL query
    
    **Warning**: This endpoint allows arbitrary SQL execution.
    In production, this should be restricted or removed for security.
    
    Useful for ad-hoc analysis and testing custom FAERS queries.
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database not available")
    
    # Simple safety check - only allow SELECT
    if not query.strip().upper().startswith("SELECT"):
        raise HTTPException(
            status_code=400,
            detail="Only SELECT queries are allowed",
        )
    
    # Add LIMIT if not present
    if "LIMIT" not in query.upper():
        query = f"{query} LIMIT {limit}"
    
    try:
        result = engine.execute_query(query).fetchall()
        columns = [desc[0] for desc in engine.execute_query(query).description]
        
        # Convert to list of dicts
        data = [dict(zip(columns, row)) for row in result]
        
        return {
            "query": query,
            "row_count": len(data),
            "columns": columns,
            "data": data,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query error: {str(e)}")
