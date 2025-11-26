"""Example: Process OpenFDA adverse event data."""

from pathlib import Path

from fda_engine.models import load_config
from fda_engine.monitoring import configure_logging
from fda_engine.orchestration import Pipeline


def main():
    """Process FDA adverse event data."""
    # Load configuration from .env.development and config/development.yaml
    config = load_config(env="development")

    # Create pipeline
    pipeline = Pipeline(config)

    # Find JSON files
    raw_data_path = Path("data/raw")
    json_files = list(raw_data_path.glob("*.json"))

    if not json_files:
        print(f"No JSON files found in {raw_data_path}")
        print("Place your OpenFDA JSON files in data/raw/ directory")
        return

    print(f"Found {len(json_files)} JSON files")

    # Process files
    print("Processing files...")
    stats = pipeline.process_json_files(
        json_files,
        table_name="adverse_events",
        infer_schema=True,
    )

    print("\n=== Processing Complete ===")
    print(f"Records Read: {stats['records_read']:,}")
    print(f"Records Flattened: {stats['records_flattened']:,}")
    print(f"Records Written: {stats['records_written']:,}")
    print(f"Files Processed: {stats['files_processed']}")
    print(f"Duration: {stats.get('duration_seconds', 0):.2f} seconds")

    # Create DuckDB tables
    print("\n=== Creating DuckDB Tables ===")
    engine = pipeline.create_duckdb_tables(database_path=Path("fda.db"))

    print(f"Created {len(engine.list_tables())} tables")

    # Run example queries
    print("\n=== Example Queries ===")

    # Total records
    result = engine.query_to_df("SELECT COUNT(*) as total FROM adverse_events")
    print(f"Total records: {result['total'].iloc[0]:,}")

    # Sample data
    print("\nSample data:")
    sample = engine.query_to_df("SELECT * FROM adverse_events LIMIT 5")
    print(sample.to_string())

    print("\n=== Success! ===")
    print("Query your data:")
    print("  uv run fda-engine query 'SELECT * FROM adverse_events LIMIT 10' --database fda.db")


if __name__ == "__main__":
    main()
