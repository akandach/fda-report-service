"""
Drug Safety Router
Endpoints for querying FAERS (FDA Adverse Event Reporting System) drug safety reports
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Query
import os

router = APIRouter()


def get_db_engine():
    """Get database engine from app state"""
    from fda_engine.api.main import state
    return state.get("db_engine")


def get_parquet_path() -> str:
    """Get parquet file path from configuration"""
    from fda_engine.api.main import state
    config = state.get("config")
    if config:
        parquet_dir = config.storage.parquet_path
        parquet_pattern = getattr(config.storage, 'parquet_pattern', '**/*.parquet')
        # Use fda_data directory for partitioned data
        return f"{parquet_dir}/fda_data/{parquet_pattern}"
    return "data/parquet/fda_data/**/*.parquet"  # Default fallback for partitioned data


def get_parquet_base_dir() -> str:
    """Get base parquet directory (without pattern) for existence checks"""
    from fda_engine.api.main import state
    config = state.get("config")
    if config:
        return f"{config.storage.parquet_path}/fda_data"
    return "data/parquet/fda_data"


@router.get("/drug-safety/total-reports")
async def get_total_safety_reports() -> Dict[str, Any]:
    """
    Get total count of unique safety reports in FAERS database.
    
    **Example:**
    ```
    GET /api/v1/drug-safety/total-reports
    ```
    
    **Response:**
    ```json
    {
      "total_reports": 86821,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet"
    }
    ```
    
    SQL Query:
    ```sql
    SELECT COUNT(DISTINCT report_number) 
    FROM read_parquet('data/parquet/device_events.parquet');
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404, 
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file
        # Using report_number as unique identifier (similar to safetyreportid)
        query = f"""
            SELECT COUNT(DISTINCT report_number) as total_reports
            FROM read_parquet('{parquet_path}', union_by_name=true)
        """
        
        result = engine.execute_query(query).fetchone()
        total_reports = result[0] if result else 0
        
        return {
            "total_reports": total_reports,
            "database": "FAERS",
            "source": parquet_path
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying FAERS data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug")
async def get_reports_by_drug(
    drug_name: str = Query(..., description="Medicinal product name (case-insensitive)", example="ALARIS SYSTEM")
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific drug.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-drug?drug_name=ALARIS SYSTEM
    GET /api/v1/drug-safety/reports-by-drug?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM
    GET /api/v1/drug-safety/reports-by-drug?drug_name=alaris system  (case-insensitive)
    ```
    
    **Sample Drugs:**
    - `ALARIS SYSTEM` → 1,100 reports
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` → 3,816 reports
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY` → 4,402 reports
    
    **Response:**
    ```json
    {
      "drug_name": "ALARIS SYSTEM",
      "report_count": 1100,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports mentioning this drug"
    }
    ```
    
    SQL Query:
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE LOWER(device_brand_name) = LOWER(?)
       OR LOWER(device_generic_name) = LOWER(?)
       OR LOWER(manufacturer_name) = LOWER(?);
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file with SQL injection protection
        # Using device/manufacturer name fields as proxy for drug/product name
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
               OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
               OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}')
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "drug_name": drug_name,
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports mentioning this drug"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying FAERS drug data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug-event")
async def get_reports_by_drug_event(
    drug_name: str = Query(..., description="Drug/device name (case-insensitive)", example="ALARIS SYSTEM"),
    event_type: str = Query(..., description="Event type (Injury, Malfunction, Death, Other)", example="Malfunction")
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific drug-event pair.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-drug-event?drug_name=ALARIS SYSTEM&event_type=Malfunction
    GET /api/v1/drug-safety/reports-by-drug-event?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&event_type=Injury
    GET /api/v1/drug-safety/reports-by-drug-event?drug_name=T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY&event_type=Malfunction
    ```
    
    **Sample Combinations:**
    - `ALARIS SYSTEM` + `Malfunction` → 1,098 reports
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` + `Injury` → 71 reports
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY` + `Malfunction` → 3,933 reports
    - `NOBELREPLACE CC PMC RP 4.3X10MM` + `Injury` → 963 reports
    
    **Available Event Types:**
    - `Injury` (58,081 total reports)
    - `Malfunction` (36,556 total reports)
    - `Death` (347 total reports)
    - `Other` (13 total reports)
    
    **Response:**
    ```json
    {
      "drug_name": "ALARIS SYSTEM",
      "event_type": "Malfunction",
      "report_count": 1098,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports for this drug-event combination"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT r.safetyreportid)
    FROM jsuitefaers.reaction r
    JOIN jsuitefaers.drug d ON r.safetyreportid = d.safetyreportid
    WHERE d.medicinalproduct = ? AND r.reactionmeddrapt = ?;
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE (device_brand_name = ? OR device_generic_name = ? OR manufacturer_name = ?)
      AND event_type = ?;
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    if not event_type or not event_type.strip():
        raise HTTPException(status_code=400, detail="Event type cannot be empty")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file with SQL injection protection
        # Matches drug AND event type
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE (LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
                   OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
                   OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}'))
              AND LOWER(event_type) = LOWER('{event_type.replace("'", "''")}')
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "drug_name": drug_name,
            "event_type": event_type,
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports for this drug-event combination"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying drug-event data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-event")
async def get_reports_by_event(
    event_type: str = Query(..., description="Event type (Injury, Malfunction, Death, Other)", example="Injury")
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific event type.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-event?event_type=Injury
    GET /api/v1/drug-safety/reports-by-event?event_type=Malfunction
    GET /api/v1/drug-safety/reports-by-event?event_type=Death
    GET /api/v1/drug-safety/reports-by-event?event_type=injury  (case-insensitive)
    ```
    
    **Available Event Types with Expected Counts:**
    - `Injury` → 58,081 reports
    - `Malfunction` → 36,556 reports
    - `Death` → 347 reports
    - `Other` → 13 reports
    
    **Response:**
    ```json
    {
      "event_type": "Injury",
      "report_count": 58081,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports for this event type"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT r.safetyreportid)
    FROM jsuitefaers.reaction r
    WHERE r.reactionmeddrapt = ?;
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE event_type = ?;
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not event_type or not event_type.strip():
        raise HTTPException(status_code=400, detail="Event type cannot be empty")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file with SQL injection protection
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE LOWER(event_type) = LOWER('{event_type.replace("'", "''")}')
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "event_type": event_type,
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports for this event type"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying event data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug-event-gender")
async def get_reports_by_drug_event_gender(
    drug_name: str = Query(..., description="Drug/device name (case-insensitive)", example="ALARIS SYSTEM"),
    event_type: str = Query(..., description="Event type (Injury, Malfunction, Death, Other)", example="Malfunction"),
    patient_sex: str = Query(..., description="Patient sex (Male, Female, Unknown)", example="Male")
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific drug-event-gender combination.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-drug-event-gender?drug_name=ALARIS SYSTEM&event_type=Malfunction&patient_sex=Male
    GET /api/v1/drug-safety/reports-by-drug-event-gender?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&event_type=Injury&patient_sex=Female
    GET /api/v1/drug-safety/reports-by-drug-event-gender?drug_name=T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY&event_type=Malfunction&patient_sex=Unknown
    ```
    
    **Sample Combinations:**
    - `ALARIS SYSTEM` + `Malfunction` + `Male` → 631 reports
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` + `Injury` + `Female` → 28 reports
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY` + `Malfunction` + `Male` → 1,795 reports
    
    **Available Patient Sex Values:**
    - `Male` (40,998 total reports)
    - `Female` (25,463 total reports)
    - `Unknown` (27,383 total reports)
    
    **Available Event Types:**
    - `Injury`, `Malfunction`, `Death`, `Other`
    
    **Response:**
    ```json
    {
      "drug_name": "ALARIS SYSTEM",
      "event_type": "Malfunction",
      "patient_sex": "Male",
      "report_count": 631,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports for this drug-event-gender combination"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT r.safetyreportid)
    FROM jsuitefaers.reaction r
    JOIN jsuitefaers.drug d ON r.safetyreportid = d.safetyreportid
    JOIN jsuitefaers.patient p ON d.safetyreportid = p.safetyreportid
    WHERE LOWER(d.medicinalproduct) = LOWER(?)
      AND LOWER(r.reactionmeddrapt) = LOWER(?)
      AND LOWER(p.patientsex) = LOWER(?);
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE (device_brand_name = ? OR device_generic_name = ? OR manufacturer_name = ?)
      AND event_type = ?
      AND patient_patient_sex = ?;
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    if not event_type or not event_type.strip():
        raise HTTPException(status_code=400, detail="Event type cannot be empty")
    
    if not patient_sex or not patient_sex.strip():
        raise HTTPException(status_code=400, detail="Patient sex cannot be empty")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file with SQL injection protection
        # Matches drug AND event type AND patient sex
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE (LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
                   OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
                   OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}'))
              AND LOWER(event_type) = LOWER('{event_type.replace("'", "''")}')
              AND LOWER(patient_patient_sex) = LOWER('{patient_sex.replace("'", "''")}')
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "drug_name": drug_name,
            "event_type": event_type,
            "patient_sex": patient_sex,
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports for this drug-event-gender combination"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying drug-event-gender data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug-event-age")
async def get_reports_by_drug_event_age(
    drug_name: str = Query(..., description="Drug/device name (case-insensitive)", example="DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM"),
    event_type: str = Query(..., description="Event type (Injury, Malfunction, Death, Other)", example="Malfunction"),
    min_age: int = Query(..., description="Minimum age (inclusive)", example=65, ge=0, le=120),
    max_age: int = Query(..., description="Maximum age (inclusive)", example=75, ge=0, le=120)
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific drug-event combination within an age range.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-drug-event-age?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&event_type=Malfunction&min_age=65&max_age=75
    GET /api/v1/drug-safety/reports-by-drug-event-age?drug_name=T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY&event_type=Malfunction&min_age=18&max_age=30
    GET /api/v1/drug-safety/reports-by-drug-event-age?drug_name=ALARIS SYSTEM&event_type=Injury&min_age=50&max_age=80
    ```
    
    **Sample Combinations:**
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` + `Malfunction` + `Age 65-75` → 979 reports
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` + `Malfunction` + `Age 18-30` → 170 reports
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY` + `Malfunction` + `Age 40-60` → 453 reports
    
    **Age Data Format:**
    - Source column `patient_patient_age` contains values like: "65 YR", "55 YR", "NA"
    - Numeric age is extracted using regex pattern: `([0-9]+)`
    - Records with "NA" or non-numeric ages are excluded
    - Total records with valid numeric age: ~67,000
    
    **Common Age Ranges:**
    - Pediatric: 0-17
    - Young Adult: 18-30
    - Adult: 31-64
    - Senior: 65+
    
    **Response:**
    ```json
    {
      "drug_name": "DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM",
      "event_type": "Malfunction",
      "age_range": {
        "min": 65,
        "max": 75
      },
      "report_count": 979,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports for this drug-event-age combination"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT r.safetyreportid)
    FROM jsuitefaers.reaction r
    JOIN jsuitefaers.drug d ON r.safetyreportid = d.safetyreportid
    JOIN jsuitefaers.patient p ON d.safetyreportid = p.safetyreportid
    WHERE LOWER(d.medicinalproduct) = LOWER(?)
      AND LOWER(r.reactionmeddrapt) = LOWER(?)
      AND p.patientage >= ? AND p.patientage <= ?;
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE (device_brand_name = ? OR device_generic_name = ? OR manufacturer_name = ?)
      AND event_type = ?
      AND TRY_CAST(REGEXP_EXTRACT(patient_patient_age, '([0-9]+)', 1) AS INTEGER) BETWEEN ? AND ?;
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    if not event_type or not event_type.strip():
        raise HTTPException(status_code=400, detail="Event type cannot be empty")
    
    if min_age > max_age:
        raise HTTPException(status_code=400, detail="Minimum age cannot be greater than maximum age")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file with SQL injection protection
        # Extracts numeric age from VARCHAR column like "65 YR" using regex
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE (LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
                   OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
                   OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}'))
              AND LOWER(event_type) = LOWER('{event_type.replace("'", "''")}')
              AND TRY_CAST(REGEXP_EXTRACT(patient_patient_age, '([0-9]+)', 1) AS INTEGER) 
                  BETWEEN {min_age} AND {max_age}
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "drug_name": drug_name,
            "event_type": event_type,
            "age_range": {
                "min": min_age,
                "max": max_age
            },
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports for this drug-event-age combination"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying drug-event-age data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug-event-country")
async def get_reports_by_drug_event_country(
    drug_name: str = Query(..., description="Drug/device name (case-insensitive)", example="DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM"),
    event_type: str = Query(..., description="Event type (Injury, Malfunction, Death, Other)", example="Malfunction"),
    country_code: str = Query(..., description="Reporter country code (2-3 letter code)", example="US", max_length=10)
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific drug-event combination by reporter country.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-drug-event-country?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&event_type=Malfunction&country_code=US
    GET /api/v1/drug-safety/reports-by-drug-event-country?drug_name=T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY&event_type=Malfunction&country_code=US
    GET /api/v1/drug-safety/reports-by-drug-event-country?drug_name=NOBELREPLACE CC PMC RP 4.3X10MM&event_type=Injury&country_code=CH
    ```
    
    **Sample Combinations:**
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` + `Malfunction` + `US` → 2,993 reports
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY` + `Malfunction` + `US` → 2,781 reports
    - `NOBELREPLACE CC PMC RP 4.3X10MM` + `Injury` + `CH` (Switzerland) → 797 reports
    
    **Common Country Codes:**
    - `US` - United States (36,886 reports)
    - `CH` - Switzerland (13,062 reports)
    - `SP` - Spain (3,740 reports)
    - `GM` - Germany (2,988 reports)
    - `JA` - Japan (2,789 reports)
    - `IT` - Italy (2,465 reports)
    - `FR` - France (2,431 reports)
    - `CA` - Canada (2,258 reports)
    - `UK` - United Kingdom (1,064 reports)
    - `IN` - India (1,344 reports)
    
    **Data Notes:**
    - Source column: `reporter_country_code`
    - Total reports with country code: 86,821
    - Country codes are 2-3 letter abbreviations
    - Some records may have empty country codes
    
    **Response:**
    ```json
    {
      "drug_name": "DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM",
      "event_type": "Malfunction",
      "country_code": "US",
      "report_count": 2993,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports for this drug-event-country combination"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT r.safetyreportid)
    FROM jsuitefaers.reaction r
    JOIN jsuitefaers.drug d ON r.safetyreportid = d.safetyreportid
    JOIN jsuitefaers.casedetails1 c ON d.safetyreportid = c.safetyreportid
    WHERE LOWER(d.medicinalproduct) = LOWER(?)
      AND LOWER(r.reactionmeddrapt) = LOWER(?)
      AND LOWER(c.occurcountry) = LOWER(?);
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE (device_brand_name = ? OR device_generic_name = ? OR manufacturer_name = ?)
      AND event_type = ?
      AND reporter_country_code = ?;
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    if not event_type or not event_type.strip():
        raise HTTPException(status_code=400, detail="Event type cannot be empty")
    
    if not country_code or not country_code.strip():
        raise HTTPException(status_code=400, detail="Country code cannot be empty")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file with SQL injection protection
        # Uses reporter_country_code which corresponds to occurcountry in the original query
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE (LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
                   OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
                   OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}'))
              AND LOWER(event_type) = LOWER('{event_type.replace("'", "''")}')
              AND LOWER(reporter_country_code) = LOWER('{country_code.replace("'", "''")}')
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "drug_name": drug_name,
            "event_type": event_type,
            "country_code": country_code.upper(),
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports for this drug-event-country combination"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying drug-event-country data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug-event-seriousness")
async def get_reports_by_drug_event_seriousness(
    drug_name: str = Query(..., description="Drug/device name (case-insensitive)", example="NOBELREPLACE CC PMC RP 4.3X10MM"),
    event_type: str = Query(..., description="Event type (Injury, Malfunction, Death, Other)", example="Injury"),
    is_serious: bool = Query(..., description="Whether the event is serious (true) or not serious (false)", example=True)
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific drug-event combination filtered by seriousness.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-drug-event-seriousness?drug_name=NOBELREPLACE CC PMC RP 4.3X10MM&event_type=Injury&is_serious=true
    GET /api/v1/drug-safety/reports-by-drug-event-seriousness?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&event_type=Malfunction&is_serious=false
    GET /api/v1/drug-safety/reports-by-drug-event-seriousness?drug_name=T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY&event_type=Malfunction&is_serious=true
    ```
    
    **Sample Combinations:**
    - `NOBELREPLACE CC PMC RP 4.3X10MM` + `Injury` + `Serious` → 962 reports
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` + `Malfunction` + `Not Serious` → 3,743 reports
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY` + `Malfunction` + `Not Serious` → 3,918 reports
    
    **Seriousness Distribution:**
    - Serious events (`Y`): 49,972 reports
    - Not serious events (`N`): 36,853 reports
    
    **Event Type Distribution:**
    - `Injury`: 49,909 reports (often serious)
    - `Malfunction`: 36,555 reports (often not serious)
    - `Death`: 347 reports (always serious)
    - `Other`: 13 reports
    
    **Data Notes:**
    - Source column: `adverse_event_flag`
    - Values: `Y` (serious), `N` (not serious)
    - Serious events include death, life-threatening situations, hospitalizations, disabilities, etc.
    - Injury events are typically marked as serious
    - Malfunction events are typically marked as not serious
    
    **Response:**
    ```json
    {
      "drug_name": "NOBELREPLACE CC PMC RP 4.3X10MM",
      "event_type": "Injury",
      "is_serious": true,
      "report_count": 962,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports for this drug-event-seriousness combination"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT r.safetyreportid)
    FROM jsuitefaers.reaction r
    JOIN jsuitefaers.drug d ON r.safetyreportid = d.safetyreportid
    JOIN jsuitefaers.casedetails1 c ON d.safetyreportid = c.safetyreportid
    WHERE LOWER(d.medicinalproduct) = LOWER(?)
      AND LOWER(r.reactionmeddrapt) = LOWER(?)
      AND c.serious = ?;
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE (device_brand_name = ? OR device_generic_name = ? OR manufacturer_name = ?)
      AND event_type = ?
      AND adverse_event_flag = ?;  -- 'Y' for serious, 'N' for not serious
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    if not event_type or not event_type.strip():
        raise HTTPException(status_code=400, detail="Event type cannot be empty")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Convert boolean to Y/N flag
        serious_flag = 'Y' if is_serious else 'N'
        
        # Execute query directly on Parquet file with SQL injection protection
        # Uses adverse_event_flag which corresponds to serious in the original query
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE (LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
                   OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
                   OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}'))
              AND LOWER(event_type) = LOWER('{event_type.replace("'", "''")}')
              AND adverse_event_flag = '{serious_flag}'
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "drug_name": drug_name,
            "event_type": event_type,
            "is_serious": is_serious,
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports for this drug-event-seriousness combination"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying drug-event-seriousness data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug-date-range")
async def get_reports_by_drug_date_range(
    drug_name: str = Query(..., description="Drug/device name (case-insensitive)", example="DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM"),
    start_date: str = Query(..., description="Start date in YYYYMMDD format", example="20250801", regex="^[0-9]{8}$"),
    end_date: str = Query(..., description="End date in YYYYMMDD format", example="20250831", regex="^[0-9]{8}$")
) -> Dict[str, Any]:
    """
    Get count of safety reports for a specific drug within a date range.
    
    **Examples:**
    ```
    GET /api/v1/drug-safety/reports-by-drug-date-range?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&start_date=20250801&end_date=20250831
    GET /api/v1/drug-safety/reports-by-drug-date-range?drug_name=T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY&start_date=20250701&end_date=20250731
    GET /api/v1/drug-safety/reports-by-drug-date-range?drug_name=ALARIS SYSTEM&start_date=20250901&end_date=20250930
    ```
    
    **Sample Combinations:**
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM` + `August 2025` (20250801-20250831) → 1,264 reports
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY` + `July 2025` (20250701-20250731) → 1,456 reports
    - `ALARIS SYSTEM` + `September 2025` (20250901-20250930) → 367 reports
    
    **Date Format:**
    - Format: `YYYYMMDD` (e.g., 20250801 for August 1, 2025)
    - Source column: `date_received`
    - Data range: 2025-07-01 to 2025-09-30
    - Total reports with dates: 86,821
    
    **Common Date Ranges:**
    - July 2025: 20250701 - 20250731
    - August 2025: 20250801 - 20250831
    - September 2025: 20250901 - 20250930
    - Q3 2025: 20250701 - 20250930
    
    **Top Devices by Report Volume:**
    - `T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY`: 4,402 reports (Jul-Sep 2025)
    - `DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM`: 3,816 reports (Jul-Sep 2025)
    - `MINIMED 780G US SYSTEM BLE CONNECT 3.0 MG/DL`: 1,684 reports (Jul-Sep 2025)
    
    **Response:**
    ```json
    {
      "drug_name": "DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM",
      "date_range": {
        "start": "20250801",
        "end": "20250831"
      },
      "report_count": 1264,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports for this drug within the date range"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT d.safetyreportid)
    FROM jsuitefaers.drug d
    JOIN jsuitefaers.casedetails1 c ON d.safetyreportid = c.safetyreportid
    WHERE LOWER(d.medicinalproduct) = LOWER(?)
      AND c.receivedate BETWEEN ? AND ?;
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE (device_brand_name = ? OR device_generic_name = ? OR manufacturer_name = ?)
      AND date_received BETWEEN ? AND ?;
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    # Validate date format (already enforced by regex, but double-check)
    if len(start_date) != 8 or len(end_date) != 8:
        raise HTTPException(status_code=400, detail="Dates must be in YYYYMMDD format")
    
    if start_date > end_date:
        raise HTTPException(status_code=400, detail="Start date cannot be after end date")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Execute query directly on Parquet file with SQL injection protection
        # Uses date_received which corresponds to receivedate in the original query
        query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE (LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
                   OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
                   OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}'))
              AND date_received BETWEEN '{start_date}' AND '{end_date}'
        """
        
        result = engine.execute_query(query).fetchone()
        report_count = result[0] if result else 0
        
        return {
            "drug_name": drug_name,
            "date_range": {
                "start": start_date,
                "end": end_date
            },
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports for this drug within the date range"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying drug date range data: {str(e)}"
        )


@router.get("/drug-safety/reports-by-drug-event-all-filters")
async def get_reports_by_drug_event_all_filters(
    drug_name: str = Query(..., description="Drug/device name (case-insensitive)", example="DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM"),
    event_type: str = Query(..., description="Event type (Injury, Malfunction, Death, Other)", example="Malfunction"),
    patient_sex: Optional[str] = Query(None, description="Patient sex (Male, Female, Unknown) - optional", example="Male"),
    min_age: Optional[int] = Query(None, description="Minimum age (inclusive) - optional", ge=0, le=120),
    max_age: Optional[int] = Query(None, description="Maximum age (inclusive) - optional", ge=0, le=120),
    country_code: Optional[str] = Query(None, description="Reporter country code (2-3 letter code) - optional", max_length=10),
    is_serious: Optional[bool] = Query(None, description="Whether the event is serious - optional"),
    start_date: Optional[str] = Query(None, description="Start date in YYYYMMDD format - optional", regex="^[0-9]{8}$"),
    end_date: Optional[str] = Query(None, description="End date in YYYYMMDD format - optional", regex="^[0-9]{8}$")
) -> Dict[str, Any]:
    """
    Get count of safety reports for a drug-event combination with optional filters for gender, age, country, seriousness, and date range.
    
    **Examples:**
    ```
    # All filters
    GET /api/v1/drug-safety/reports-by-drug-event-all-filters?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&event_type=Malfunction&patient_sex=Male&min_age=65&max_age=75&country_code=US&is_serious=false&start_date=20250801&end_date=20250831
    
    # Only required filters (drug + event)
    GET /api/v1/drug-safety/reports-by-drug-event-all-filters?drug_name=DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM&event_type=Malfunction
    
    # Partial filters (drug + event + gender + age)
    GET /api/v1/drug-safety/reports-by-drug-event-all-filters?drug_name=T:SLIM X2 INSULIN PUMP WITH CONTROL-IQ TECHNOLOGY&event_type=Malfunction&patient_sex=Female&min_age=18&max_age=30
    
    # Date and seriousness filters only
    GET /api/v1/drug-safety/reports-by-drug-event-all-filters?drug_name=ALARIS SYSTEM&event_type=Injury&is_serious=true&start_date=20250901&end_date=20250930
    ```
    
    **Sample Combinations:**
    - `DEXCOM G7` + `Malfunction` + `Male` + `Age 65-75` + `US` + `Not Serious` + `Aug 2025` → ~200 reports
    - `T:SLIM X2` + `Malfunction` + `Female` + `Age 18-30` → ~200 reports
    - `ALARIS SYSTEM` + `Injury` + `Serious` + `Sep 2025` → ~5 reports
    - `DEXCOM G7` + `Malfunction` (no optional filters) → 3,816 reports
    
    **Filter Details:**
    - **Required:** `drug_name`, `event_type`
    - **Optional:** `patient_sex`, `min_age`, `max_age`, `country_code`, `is_serious`, `start_date`, `end_date`
    - All optional filters can be used independently or in combination
    - Omitted filters are ignored (no filtering applied)
    
    **Age Filter:**
    - Both `min_age` and `max_age` must be provided together or both omitted
    - Age extracted from VARCHAR field like "65 YR" using regex
    
    **Date Filter:**
    - Both `start_date` and `end_date` must be provided together or both omitted
    - Format: YYYYMMDD (e.g., 20250801)
    
    **Response:**
    ```json
    {
      "drug_name": "DEXCOM G7 CONTINUOUS GLUCOSE MONITORING SYSTEM",
      "event_type": "Malfunction",
      "filters": {
        "patient_sex": "Male",
        "age_range": {"min": 65, "max": 75},
        "country_code": "US",
        "is_serious": false,
        "date_range": {"start": "20250801", "end": "20250831"}
      },
      "report_count": 198,
      "database": "FAERS",
      "source": "data/parquet/device_events.parquet",
      "note": "Count represents unique safety reports matching all specified filters"
    }
    ```
    
    Original SQL Query:
    ```sql
    SELECT COUNT(DISTINCT r.safetyreportid) AS a_count
    FROM jsuitefaers.reaction r
    JOIN jsuitefaers.drug d ON r.safetyreportid = d.safetyreportid
    JOIN jsuitefaers.casedetails1 c ON d.safetyreportid = c.safetyreportid
    WHERE LOWER(d.medicinalproduct) = LOWER(?)
      AND LOWER(r.reactionmeddrapt) = LOWER(?)
      AND (LOWER(c.patientsex) = LOWER(?) OR ? IS NULL)
      AND (c.patientage BETWEEN ? AND ? OR (? IS NULL AND ? IS NULL))
      AND (LOWER(c.occurcountry) = LOWER(?) OR ? IS NULL)
      AND (c.serious = ? OR ? IS NULL)
      AND (c.receivedate BETWEEN ? AND ? OR (? IS NULL AND ? IS NULL));
    ```
    
    Adapted Query (using Parquet):
    ```sql
    SELECT COUNT(DISTINCT report_number)
    FROM read_parquet('data/parquet/device_events.parquet')
    WHERE (device_brand_name = ? OR device_generic_name = ? OR manufacturer_name = ?)
      AND event_type = ?
      AND (patient_patient_sex = ? OR ? IS NULL)
      AND (TRY_CAST(REGEXP_EXTRACT(patient_patient_age, '([0-9]+)', 1) AS INTEGER) BETWEEN ? AND ? OR (? IS NULL AND ? IS NULL))
      AND (reporter_country_code = ? OR ? IS NULL)
      AND (adverse_event_flag = ? OR ? IS NULL)
      AND (date_received BETWEEN ? AND ? OR (? IS NULL AND ? IS NULL));
    ```
    """
    engine = get_db_engine()
    if not engine:
        raise HTTPException(status_code=503, detail="Database engine not initialized")
    
    if not drug_name or not drug_name.strip():
        raise HTTPException(status_code=400, detail="Drug name cannot be empty")
    
    if not event_type or not event_type.strip():
        raise HTTPException(status_code=400, detail="Event type cannot be empty")
    
    # Validate age range if provided
    if (min_age is not None and max_age is None) or (min_age is None and max_age is not None):
        raise HTTPException(status_code=400, detail="Both min_age and max_age must be provided together or both omitted")
    
    if min_age is not None and max_age is not None and min_age > max_age:
        raise HTTPException(status_code=400, detail="Minimum age cannot be greater than maximum age")
    
    # Validate date range if provided
    if (start_date is not None and end_date is None) or (start_date is None and end_date is not None):
        raise HTTPException(status_code=400, detail="Both start_date and end_date must be provided together or both omitted")
    
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(status_code=400, detail="Start date cannot be after end date")
    
    try:
        # Get parquet path from config
        parquet_path = get_parquet_path()
        parquet_dir = get_parquet_base_dir()
        
        if not os.path.exists(parquet_dir):
            raise HTTPException(
                status_code=404,
                detail=f"Data directory not found: {parquet_dir}"
            )
        
        # Build dynamic query with optional filters
        base_query = f"""
            SELECT COUNT(DISTINCT report_number) as report_count
            FROM read_parquet('{parquet_path}', union_by_name=true)
            WHERE (LOWER(device_brand_name) = LOWER('{drug_name.replace("'", "''")}') 
                   OR LOWER(device_generic_name) = LOWER('{drug_name.replace("'", "''")}')
                   OR LOWER(manufacturer_name) = LOWER('{drug_name.replace("'", "''")}'))
              AND LOWER(event_type) = LOWER('{event_type.replace("'", "''")}')
        """
        
        # Add optional filters
        if patient_sex:
            safe_sex = patient_sex.replace("'", "''")
            base_query += f"\n              AND LOWER(patient_patient_sex) = LOWER('{safe_sex}')"
        
        if min_age is not None and max_age is not None:
            base_query += f"\n              AND TRY_CAST(REGEXP_EXTRACT(patient_patient_age, '([0-9]+)', 1) AS INTEGER) BETWEEN {min_age} AND {max_age}"
        
        if country_code:
            safe_country = country_code.replace("'", "''")
            base_query += f"\n              AND LOWER(reporter_country_code) = LOWER('{safe_country}')"
        
        if is_serious is not None:
            serious_flag = 'Y' if is_serious else 'N'
            base_query += f"\n              AND adverse_event_flag = '{serious_flag}'"
        
        if start_date and end_date:
            base_query += f"\n              AND date_received BETWEEN '{start_date}' AND '{end_date}'"
        
        result = engine.execute_query(base_query).fetchone()
        report_count = result[0] if result else 0
        
        # Build filters object for response
        filters = {}
        if patient_sex:
            filters["patient_sex"] = patient_sex
        if min_age is not None and max_age is not None:
            filters["age_range"] = {"min": min_age, "max": max_age}
        if country_code:
            filters["country_code"] = country_code.upper()
        if is_serious is not None:
            filters["is_serious"] = is_serious
        if start_date and end_date:
            filters["date_range"] = {"start": start_date, "end": end_date}
        
        return {
            "drug_name": drug_name,
            "event_type": event_type,
            "filters": filters if filters else None,
            "report_count": report_count,
            "database": "FAERS",
            "source": parquet_path,
            "note": "Count represents unique safety reports matching all specified filters"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error querying drug-event with filters: {str(e)}"
        )
