"""Command-line interface for FDA aggregation engine."""

from pathlib import Path
from typing import Optional

import click
import yaml
from rich.console import Console
from rich.table import Table

from fda_engine.models import EngineConfig, load_config
from fda_engine.monitoring import configure_logging
from fda_engine.orchestration import IncrementalPipeline, Pipeline

console = Console()


@click.group()
@click.option("--config", type=click.Path(exists=True), help="Configuration file path")
@click.option("--env", default=None, help="Environment (development, production)")
@click.option("--log-level", default=None, help="Logging level")
@click.pass_context
def main(ctx, config, env, log_level):
    """FDA Data Aggregation Engine - Process OpenFDA JSON data efficiently."""
    # Load configuration with priority: .env > config file > YAML > defaults
    config_file = Path(config) if config else None
    engine_config = load_config(env=env, config_file=config_file)

    # Override log level if specified
    if log_level:
        engine_config.monitoring.log_level = log_level

    # Configure logging
    configure_logging(
        log_level=engine_config.monitoring.log_level,
        log_format=engine_config.monitoring.log_format,
        log_file=engine_config.monitoring.log_file,
    )

    ctx.obj = {"config": engine_config}


@main.command()
@click.argument("input_dir", type=click.Path(exists=True))
@click.option("--table-name", default="fda_data", help="Output table name")
@click.option("--pattern", default="*.json", help="File pattern to match")
@click.option("--incremental", is_flag=True, help="Process only new files")
@click.option("--parallel/--no-parallel", default=True, help="Enable parallel processing")
@click.option("--workers", default=4, help="Number of parallel workers")
@click.option("--fast/--no-fast", default=False, help="Ultra-fast mode (skip flattening)")
@click.pass_context
def process(ctx, input_dir, table_name, pattern, incremental, parallel, workers, fast):
    """Process JSON files from INPUT_DIR."""
    config = ctx.obj["config"]
    input_path = Path(input_dir)

    # Find JSON files
    json_files = list(input_path.glob(pattern))

    if not json_files:
        console.print(f"[yellow]No JSON files found matching pattern '{pattern}'[/yellow]")
        return

    console.print(f"[green]Found {len(json_files)} JSON files[/green]")
    
    if fast:
        console.print(f"[cyan]⚡ ULTRA-FAST MODE: Using DuckDB direct JSON reading[/cyan]")
    elif parallel and len(json_files) > 1:
        console.print(f"[cyan]Using parallel processing with {workers} workers[/cyan]")

    # Create pipeline
    if incremental:
        pipeline = IncrementalPipeline(
            config=config,
            checkpoint_dir=config.storage.cache_path / "checkpoints",
            parallel=parallel,
            max_workers=workers,
            fast_mode=fast,
        )
        stats = pipeline.process_new_files(input_path, pattern=pattern)
    else:
        pipeline = Pipeline(config=config, parallel=parallel, max_workers=workers, fast_mode=fast)
        stats = pipeline.process_json_files(json_files, table_name=table_name)

    # Display statistics
    _display_stats(stats)


@main.command()
@click.option("--database", type=click.Path(), help="DuckDB database path (optional)")
@click.pass_context
def create_tables(ctx, database):
    """Create DuckDB tables from Parquet files."""
    config = ctx.obj["config"]
    db_path = Path(database) if database else None

    pipeline = Pipeline(config=config)
    engine = pipeline.create_duckdb_tables(database_path=db_path)

    tables = engine.list_tables()

    console.print(f"[green]Created {len(tables)} tables:[/green]")
    for table in tables:
        stats = engine.get_table_stats(table)
        console.print(
            f"  - {table}: {stats['row_count']:,} rows, "
            f"{stats['column_count']} columns, {stats['size_mb']:.2f} MB"
        )


@main.command()
@click.argument("sql")
@click.option("--database", type=click.Path(exists=True), help="DuckDB database path")
@click.option("--output", type=click.Path(), help="Output file (parquet or csv)")
@click.option("--format", type=click.Choice(["table", "json", "csv"]), default="table")
@click.pass_context
def query(ctx, sql, database, output, format):
    """Execute SQL query on the data."""
    from fda_engine.query import DuckDBEngine

    config = ctx.obj["config"]
    db_path = Path(database) if database else None

    engine = DuckDBEngine(database_path=db_path)

    # Execute query
    df = engine.query_to_df(sql, use_polars=False)

    if output:
        # Export results
        output_path = Path(output)
        if output_path.suffix == ".parquet":
            df.to_parquet(output_path, index=False)
        else:
            df.to_csv(output_path, index=False)
        console.print(f"[green]Results exported to {output}[/green]")
    else:
        # Display results
        if format == "table":
            _display_dataframe(df)
        elif format == "json":
            console.print(df.to_json(orient="records", indent=2))
        else:
            console.print(df.to_csv(index=False))


@main.command()
@click.pass_context
def info(ctx):
    """Display configuration and system information."""
    config = ctx.obj["config"]

    table = Table(title="FDA Aggregation Engine Configuration")
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Environment", config.environment)
    table.add_row("Raw Data Path", str(config.storage.raw_data_path))
    table.add_row("Parquet Path", str(config.storage.parquet_path))
    table.add_row("Cache Path", str(config.storage.cache_path))
    table.add_row("Batch Size", str(config.processing.batch_size))
    table.add_row("Max Workers", str(config.processing.max_workers))
    table.add_row("DuckDB Memory", config.duckdb.memory_limit)
    table.add_row("DuckDB Threads", str(config.duckdb.threads))
    table.add_row("Compression", config.storage.compression)

    console.print(table)


@main.command()
@click.pass_context
def init(ctx):
    """Initialize project directories and sample configuration."""
    config = ctx.obj["config"]

    # Create directories
    config.create_directories()

    console.print("[green]✓ Created data directories[/green]")

    # Create sample configuration
    sample_config = {
        "environment": "development",
        "storage": {
            "raw_data_path": "data/raw",
            "parquet_path": "data/parquet",
            "cache_path": "data/cache",
            "partition_by": ["year", "month"],
            "compression": "snappy",
        },
        "processing": {
            "batch_size": 10000,
            "max_workers": 4,
            "flatten_depth": 10,
            "array_handling": "explode",
        },
        "duckdb": {
            "memory_limit": "4GB",
            "threads": 4,
        },
    }

    config_path = Path("config/default.yaml")
    config_path.parent.mkdir(parents=True, exist_ok=True)

    with open(config_path, "w") as f:
        yaml.dump(sample_config, f, default_flow_style=False)

    console.print(f"[green]✓ Created sample configuration: {config_path}[/green]")
    console.print("\n[bold]Next steps:[/bold]")
    console.print("1. Place JSON files in data/raw/")
    console.print("2. Run: fda-engine process data/raw/")
    console.print("3. Query: fda-engine query 'SELECT * FROM fda_data LIMIT 10'")


def _display_stats(stats: dict) -> None:
    """Display processing statistics."""
    table = Table(title="Processing Statistics")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green", justify="right")

    for key, value in stats.items():
        if key not in ["start_time", "end_time"]:
            if isinstance(value, float):
                table.add_row(key.replace("_", " ").title(), f"{value:.2f}")
            else:
                table.add_row(key.replace("_", " ").title(), f"{value:,}")

    console.print(table)


def _display_dataframe(df, max_rows: int = 20) -> None:
    """Display DataFrame as a rich table."""
    table = Table()

    # Add columns
    for col in df.columns:
        table.add_column(str(col), style="cyan")

    # Add rows
    for _, row in df.head(max_rows).iterrows():
        table.add_row(*[str(val) for val in row])

    console.print(table)

    if len(df) > max_rows:
        console.print(f"[dim]... {len(df) - max_rows} more rows[/dim]")


if __name__ == "__main__":
    main()
