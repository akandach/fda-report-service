"""Example: Create and use materialized views."""

from pathlib import Path

from fda_engine.models import load_config
from fda_engine.query import DuckDBEngine, MaterializedViewManager


def main():
    """Create and query materialized views."""
    # Load configuration
    config = load_config(env="development")
    
    # Connect to database
    engine = DuckDBEngine(
        database_path=Path("fda.db"),
        memory_limit=config.duckdb.memory_limit,
        threads=config.duckdb.threads,
    )

    # Create view manager
    manager = MaterializedViewManager(engine)

    # Define common aggregation views
    print("=== Creating Materialized Views ===\n")

    # 1. Daily statistics
    manager.register_view(
        "daily_stats",
        """
        SELECT 
            DATE(receivedate) as report_date,
            COUNT(*) as total_reports,
            COUNT(DISTINCT safetyreportid) as unique_reports,
            AVG(CAST(patient_age as FLOAT)) as avg_patient_age
        FROM adverse_events
        WHERE receivedate IS NOT NULL
        GROUP BY report_date
        ORDER BY report_date DESC
        """,
    )

    # 2. Drug frequency
    manager.register_view(
        "drug_frequency",
        """
        SELECT 
            drug_name,
            COUNT(*) as event_count,
            COUNT(DISTINCT safetyreportid) as unique_reports,
            AVG(CAST(patient_age as FLOAT)) as avg_age,
            SUM(CASE WHEN serious = '1' THEN 1 ELSE 0 END) as serious_events
        FROM adverse_events
        WHERE drug_name IS NOT NULL
        GROUP BY drug_name
        HAVING event_count > 10
        ORDER BY event_count DESC
        """,
    )

    # 3. Manufacturer summary
    manager.register_view(
        "manufacturer_summary",
        """
        SELECT 
            manufacturer_name,
            COUNT(*) as total_events,
            COUNT(DISTINCT drug_name) as unique_drugs,
            AVG(CAST(patient_age as FLOAT)) as avg_patient_age
        FROM adverse_events
        WHERE manufacturer_name IS NOT NULL
        GROUP BY manufacturer_name
        ORDER BY total_events DESC
        """,
    )

    # Create all views
    manager.create_all()
    print("✓ Created 3 materialized views\n")

    # Query views
    print("=== Querying Views ===\n")

    # Daily stats
    print("Recent Daily Statistics:")
    df = engine.query_to_df("SELECT * FROM daily_stats LIMIT 10")
    print(df.to_string())
    print()

    # Top drugs
    print("Top 10 Drugs by Adverse Events:")
    df = engine.query_to_df("SELECT * FROM drug_frequency LIMIT 10")
    print(df.to_string())
    print()

    # Manufacturers
    print("Top Manufacturers by Events:")
    df = engine.query_to_df("SELECT * FROM manufacturer_summary LIMIT 10")
    print(df.to_string())
    print()

    # Export view
    print("=== Exporting View ===")
    engine.query_to_parquet(
        "SELECT * FROM drug_frequency",
        Path("drug_frequency_export.parquet"),
    )
    print("✓ Exported drug_frequency to drug_frequency_export.parquet")

    # Refresh views (e.g., after new data)
    print("\n=== Refreshing Views ===")
    manager.refresh_all()
    print("✓ All views refreshed")

    engine.close()


if __name__ == "__main__":
    main()
