"""Example: Incremental processing with checkpoints."""

from pathlib import Path

from fda_engine.models import load_config
from fda_engine.monitoring import configure_logging
from fda_engine.orchestration import IncrementalPipeline


def main():
    """Demonstrate incremental processing."""
    # Load configuration
    config = load_config(env="development")
    
    configure_logging(
        log_level=config.monitoring.log_level,
        log_format="console",
    )

    # Create incremental pipeline
    checkpoint_dir = Path("data/cache/checkpoints")
    pipeline = IncrementalPipeline(config, checkpoint_dir)

    print("=== Incremental Processing Example ===\n")

    # First run: process all files
    print("First run: Processing all files...")
    stats1 = pipeline.process_new_files(
        directory=Path("data/raw"),
        pattern="*.json",
    )

    print(f"✓ Processed {stats1.get('files_processed', 0)} files")
    print(f"  Records: {stats1.get('records_written', 0):,}\n")

    # Second run: only new files
    print("Second run: Processing only new files...")
    stats2 = pipeline.process_new_files(
        directory=Path("data/raw"),
        pattern="*.json",
    )

    print(f"✓ Processed {stats2.get('files_processed', 0)} new files")
    print(f"  Records: {stats2.get('records_written', 0):,}\n")

    print("=== Tips ===")
    print("1. Add new JSON files to data/raw/")
    print("2. Run this script again to process only new files")
    print("3. Checkpoints are stored in:", checkpoint_dir)
    print("4. Delete checkpoints to force full reprocessing")


if __name__ == "__main__":
    main()
