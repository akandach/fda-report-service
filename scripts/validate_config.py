#!/usr/bin/env python3
"""Validate configuration and show loaded values."""

import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

from fda_engine.models import load_config

console = Console()


def main():
    """Validate and display configuration."""
    try:
        # Try to load config
        config = load_config()

        console.print("\n[green]✓ Configuration loaded successfully![/green]\n")

        # Display configuration
        table = Table(title="Loaded Configuration")
        table.add_column("Section", style="cyan", width=20)
        table.add_column("Setting", style="yellow", width=30)
        table.add_column("Value", style="green")

        # Storage
        table.add_row("Storage", "Raw Data Path", str(config.storage.raw_data_path))
        table.add_row("", "Parquet Path", str(config.storage.parquet_path))
        table.add_row("", "Cache Path", str(config.storage.cache_path))
        table.add_row("", "Compression", config.storage.compression)

        # Processing
        table.add_row("Processing", "Batch Size", str(config.processing.batch_size))
        table.add_row("", "Max Workers", str(config.processing.max_workers))
        table.add_row("", "Array Handling", config.processing.array_handling)

        # DuckDB
        table.add_row("DuckDB", "Memory Limit", config.duckdb.memory_limit)
        table.add_row("", "Threads", str(config.duckdb.threads))

        # Monitoring
        table.add_row("Monitoring", "Log Level", config.monitoring.log_level)
        table.add_row("", "Log Format", config.monitoring.log_format)
        table.add_row("", "Metrics Enabled", str(config.monitoring.enable_metrics))

        console.print(table)

        # Check if directories exist
        console.print("\n[bold]Directory Status:[/bold]")
        for path_name, path in [
            ("Raw Data", config.storage.raw_data_path),
            ("Parquet", config.storage.parquet_path),
            ("Cache", config.storage.cache_path),
        ]:
            exists = path.exists()
            status = "[green]✓ exists[/green]" if exists else "[yellow]⚠ missing[/yellow]"
            console.print(f"  {path_name:12} : {path} {status}")

        console.print("\n[dim]Run 'uv run fda-engine init' to create missing directories[/dim]\n")

        return 0

    except Exception as e:
        console.print(f"\n[red]✗ Configuration error:[/red] {e}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
