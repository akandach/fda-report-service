"""Parquet storage and conversion utilities."""

from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
import structlog

logger = structlog.get_logger()


class ParquetWriter:
    """Write data to Parquet format with partitioning and compression."""

    def __init__(
        self,
        output_path: Path,
        partition_cols: Optional[List[str]] = None,
        compression: str = "snappy",
        row_group_size: int = 100_000,
        use_polars: bool = True,
    ):
        """
        Initialize Parquet writer.

        Args:
            output_path: Base path for Parquet files
            partition_cols: Columns to partition by
            compression: Compression codec (snappy, gzip, zstd, etc.)
            row_group_size: Number of rows per row group
            use_polars: Use Polars instead of Pandas for better performance
        """
        self.output_path = output_path
        self.partition_cols = partition_cols or []
        self.compression = compression
        self.row_group_size = row_group_size
        self.use_polars = use_polars
        self.logger = logger.bind(output_path=str(output_path))

        # Create output directory
        self.output_path.mkdir(parents=True, exist_ok=True)

    def write_batch(
        self,
        data: List[Dict[str, Any]],
        table_name: str = "data",
        append: bool = True,
    ) -> Path:
        """
        Write a batch of records to Parquet.

        Args:
            data: List of records
            table_name: Name for the table/file
            append: Append to existing data

        Returns:
            Path to written Parquet file
        """
        if not data:
            self.logger.warning("empty_batch", table_name=table_name)
            return self.output_path

        try:
            if self.use_polars:
                return self._write_with_polars(data, table_name, append)
            else:
                return self._write_with_pandas(data, table_name, append)

        except Exception as e:
            self.logger.error("write_failed", table_name=table_name, error=str(e))
            raise

    def _write_with_polars(
        self,
        data: List[Dict[str, Any]],
        table_name: str,
        append: bool,
    ) -> Path:
        """Write using Polars for better performance."""
        # Create Polars DataFrame
        df = pl.DataFrame(data)
        
        # Add partition column if partitioning by year_month and date_received exists
        if "year_month" in self.partition_cols and "date_received" in df.columns:
            df = df.with_columns(
                pl.col("date_received").str.slice(0, 6).alias("year_month")
            )
            self.logger.info("partition_column_added", column="year_month")
        
        # Add partition column if partitioning by year_quarter and date_received exists
        if "year_quarter" in self.partition_cols and "date_received" in df.columns:
            # Extract year (first 4 chars) and month (chars 5-6)
            # Calculate quarter: Q1=01-03, Q2=04-06, Q3=07-09, Q4=10-12
            df = df.with_columns(
                (pl.col("date_received").str.slice(0, 4) + "Q" + 
                 ((pl.col("date_received").str.slice(4, 2).cast(pl.Int32) - 1) // 3 + 1).cast(pl.Utf8))
                .alias("year_quarter")
            )
            self.logger.info("partition_column_added", column="year_quarter")

        self.logger.info(
            "writing_parquet_batch",
            table_name=table_name,
            rows=len(df),
            columns=len(df.columns),
            append=append,
            method="polars",
        )

        if self.partition_cols:
            # Partitioned write using PyArrow
            output_dir = self.output_path / table_name

            # Convert to PyArrow Table for proper partition directory structure
            table = df.to_arrow()
            
            pq.write_to_dataset(
                table,
                root_path=str(output_dir),
                partition_cols=self.partition_cols,
                compression=self.compression,
                existing_data_behavior="overwrite_or_ignore" if append else "error",
            )

            return output_dir
        else:
            # Single file write - Always use .parquet extension for consistency
            output_file = self.output_path / f"{table_name}.parquet"
            
            # Also check for file without extension (legacy/Polars issue)
            output_file_no_ext = self.output_path / table_name
            
            # If old file without extension exists, migrate it
            if output_file_no_ext.exists() and not output_file.exists():
                self.logger.warning("migrating_file_without_extension", 
                                  old=str(output_file_no_ext), 
                                  new=str(output_file))
                import shutil
                shutil.move(str(output_file_no_ext), str(output_file))

            # Handle append mode - READ BEFORE WRITE
            if append and output_file.exists():
                self.logger.info("appending_to_existing", file=str(output_file))
                try:
                    existing_df = pl.read_parquet(output_file)
                    self.logger.info("existing_records_found", count=len(existing_df))
                    
                    # Handle schema evolution - align columns
                    # Get all unique columns from both dataframes
                    all_cols = list(set(existing_df.columns) | set(df.columns))
                    
                    # Add missing columns to existing_df
                    for col in df.columns:
                        if col not in existing_df.columns:
                            existing_df = existing_df.with_columns(pl.lit(None).alias(col))
                    
                    # Add missing columns to new df
                    for col in existing_df.columns:
                        if col not in df.columns:
                            df = df.with_columns(pl.lit(None).alias(col))
                    
                    # Ensure column order matches
                    df = df.select(existing_df.columns)
                    
                    # Now concat with matching schemas
                    df = pl.concat([existing_df, df], how="vertical")
                    self.logger.info("combined_total_records", count=len(df))
                except Exception as e:
                    self.logger.error("append_failed", error=str(e))
                    raise
            else:
                self.logger.info("creating_new_file", file=str(output_file))

            # Write the file with explicit .parquet extension
            df.write_parquet(
                output_file,
                compression=self.compression,
                row_group_size=self.row_group_size,
            )
            
            self.logger.info("parquet_written", file=str(output_file), final_rows=len(df))

            return output_file

    def _write_with_pandas(
        self,
        data: List[Dict[str, Any]],
        table_name: str,
        append: bool,
    ) -> Path:
        """Write using Pandas and PyArrow."""
        # Create Pandas DataFrame
        df = pd.DataFrame(data)

        self.logger.info(
            "writing_parquet",
            table_name=table_name,
            rows=len(df),
            columns=len(df.columns),
            method="pandas",
        )

        if self.partition_cols:
            # Partitioned write
            output_dir = self.output_path / table_name

            # Convert to PyArrow Table
            table = pa.Table.from_pandas(df)

            pq.write_to_dataset(
                table,
                root_path=str(output_dir),
                partition_cols=self.partition_cols,
                compression=self.compression,
                row_group_size=self.row_group_size,
                existing_data_behavior="overwrite_or_ignore" if append else "error",
            )

            return output_dir
        else:
            # Single file write
            output_file = self.output_path / f"{table_name}.parquet"

            # Handle append mode
            if append and output_file.exists():
                existing_df = pd.read_parquet(output_file)
                df = pd.concat([existing_df, df], ignore_index=True)

            df.to_parquet(
                output_file,
                engine="pyarrow",
                compression=self.compression,
                row_group_size=self.row_group_size,
                index=False,
            )

            return output_file


class ParquetReader:
    """Read Parquet files efficiently."""

    def __init__(self, use_polars: bool = True):
        """
        Initialize Parquet reader.

        Args:
            use_polars: Use Polars for better performance
        """
        self.use_polars = use_polars
        self.logger = logger

    def read(
        self,
        file_path: Path,
        columns: Optional[List[str]] = None,
        filters: Optional[List[tuple]] = None,
    ) -> Any:
        """
        Read Parquet file.

        Args:
            file_path: Path to Parquet file or directory
            columns: Columns to read (None = all)
            filters: Row filters for predicate pushdown

        Returns:
            DataFrame (Polars or Pandas)
        """
        try:
            if self.use_polars:
                df = pl.read_parquet(file_path, columns=columns)
                self.logger.info("read_parquet", path=str(file_path), rows=len(df))
                return df
            else:
                df = pd.read_parquet(file_path, columns=columns, filters=filters)
                self.logger.info("read_parquet", path=str(file_path), rows=len(df))
                return df

        except Exception as e:
            self.logger.error("read_failed", path=str(file_path), error=str(e))
            raise

    def scan_lazy(self, file_path: Path) -> pl.LazyFrame:
        """
        Create lazy scan of Parquet file (Polars only).

        Args:
            file_path: Path to Parquet file

        Returns:
            Lazy DataFrame
        """
        if not self.use_polars:
            raise NotImplementedError("Lazy scan only available with Polars")

        return pl.scan_parquet(file_path)


class ParquetOptimizer:
    """Optimize Parquet files for better query performance."""

    def __init__(self, use_polars: bool = True):
        """Initialize optimizer."""
        self.use_polars = use_polars
        self.logger = logger

    def compact_small_files(
        self,
        input_dir: Path,
        output_path: Path,
        target_size_mb: int = 128,
    ) -> None:
        """
        Compact many small Parquet files into fewer larger files.

        Args:
            input_dir: Directory with small files
            output_path: Output path for compacted file
            target_size_mb: Target file size in MB
        """
        parquet_files = list(input_dir.glob("**/*.parquet"))

        if not parquet_files:
            self.logger.warning("no_files_found", input_dir=str(input_dir))
            return

        self.logger.info("compacting_files", file_count=len(parquet_files))

        if self.use_polars:
            # Read all files and concatenate
            dfs = [pl.read_parquet(f) for f in parquet_files]
            combined = pl.concat(dfs)

            # Write compacted file
            combined.write_parquet(
                output_path,
                compression="snappy",
                row_group_size=100_000,
            )
        else:
            # Pandas approach
            dfs = [pd.read_parquet(f) for f in parquet_files]
            combined = pd.concat(dfs, ignore_index=True)

            combined.to_parquet(
                output_path,
                engine="pyarrow",
                compression="snappy",
                row_group_size=100_000,
                index=False,
            )

        self.logger.info("compaction_complete", output=str(output_path))

    def optimize_column_order(
        self,
        file_path: Path,
        high_selectivity_cols: List[str],
    ) -> None:
        """
        Reorder columns to put frequently queried columns first.

        Args:
            file_path: Path to Parquet file
            high_selectivity_cols: Columns to place first
        """
        if self.use_polars:
            df = pl.read_parquet(file_path)

            # Reorder columns
            other_cols = [c for c in df.columns if c not in high_selectivity_cols]
            ordered_cols = high_selectivity_cols + other_cols
            df = df.select(ordered_cols)

            # Overwrite with optimized order
            df.write_parquet(file_path, compression="snappy")
        else:
            df = pd.read_parquet(file_path)

            # Reorder columns
            other_cols = [c for c in df.columns if c not in high_selectivity_cols]
            ordered_cols = high_selectivity_cols + other_cols
            df = df[ordered_cols]

            # Overwrite
            df.to_parquet(file_path, engine="pyarrow", compression="snappy", index=False)

        self.logger.info("column_order_optimized", file=str(file_path))
