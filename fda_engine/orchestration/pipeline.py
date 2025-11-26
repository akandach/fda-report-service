"""Main data processing pipeline."""

import hashlib
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

import polars as pl
import structlog

from fda_engine.ingestion import JSONReader, MultiFileReader, SchemaInferrer
from fda_engine.models import EngineConfig
from fda_engine.query import DuckDBEngine, MaterializedViewManager
from fda_engine.storage import ParquetWriter
from fda_engine.transformation.flattener import JSONFlattener, normalize_field_names

logger = structlog.get_logger()


def _process_file_streaming_worker(args: tuple) -> Path:
    """Worker function that processes file and writes to temp parquet (memory efficient)."""
    file_path, temp_file, batch_size = args
    import orjson
    
    # Stream and process in chunks to avoid memory issues
    with open(file_path, "rb") as f:
        data = orjson.loads(f.read())
    
    # Extract records
    if isinstance(data, dict) and "results" in data:
        records = data["results"]
    else:
        records = data if isinstance(data, list) else [data]
    
    # Process in chunks to limit memory
    chunk_size = batch_size
    all_chunks = []
    
    for i in range(0, len(records), chunk_size):
        chunk = records[i:i + chunk_size]
        df_chunk = pl.DataFrame(chunk)
        
        # Quick struct flattening (limit to avoid memory explosion)
        struct_cols = [col for col in df_chunk.columns if df_chunk[col].dtype == pl.Struct]
        for col in struct_cols[:5]:  # Only flatten first 5 struct columns
            try:
                df_chunk = df_chunk.unnest(col)
            except:
                df_chunk = df_chunk.with_columns(pl.col(col).cast(pl.Utf8))
        
        # Convert complex types to strings
        for col in df_chunk.columns:
            if df_chunk[col].dtype in (pl.List, pl.Struct):
                df_chunk = df_chunk.with_columns(pl.col(col).cast(pl.Utf8))
        
        all_chunks.append(df_chunk)
    
    # Concatenate chunks and write to temp file
    if all_chunks:
        df_final = pl.concat(all_chunks, how="diagonal")
        df_final.write_parquet(temp_file, compression="snappy")
    
    return temp_file


class Pipeline:
    """Main data processing pipeline."""

    def __init__(self, config: EngineConfig, parallel: bool = True, max_workers: int = 4, fast_mode: bool = False):
        """
        Initialize pipeline.

        Args:
            config: Engine configuration
            parallel: Enable parallel file processing
            max_workers: Maximum parallel workers
            fast_mode: Use ultra-fast mode (skip flattening, use DuckDB direct)
        """
        self.config = config
        self.parallel = parallel
        self.max_workers = max_workers
        self.fast_mode = fast_mode
        self.logger = logger.bind(pipeline_id=str(uuid.uuid4())[:8])

        # Create directories
        config.create_directories()

        # Initialize components
        self.flattener = JSONFlattener(
            max_depth=config.processing.flatten_depth,
            array_handling=config.processing.array_handling,
        )

        self.parquet_writer = ParquetWriter(
            output_path=config.storage.parquet_path,
            partition_cols=config.storage.partition_by,
            compression=config.storage.compression,
            row_group_size=config.storage.row_group_size,
        )

        self.schema_inferrer = SchemaInferrer()

        # Statistics
        self.stats = {
            "records_read": 0,
            "records_flattened": 0,
            "records_written": 0,
            "files_processed": 0,
            "errors": 0,
            "start_time": None,
            "end_time": None,
        }
        
        # Buffer for accumulating batches before write
        self._batch_buffer: List[Dict[str, Any]] = []

    def process_json_files(
        self,
        file_paths: List[Path],
        table_name: str = "fda_data",
        infer_schema: bool = True,
    ) -> Dict[str, Any]:
        """
        Process multiple JSON files with optimized bulk processing.

        Args:
            file_paths: List of JSON file paths
            table_name: Name for the output table
            infer_schema: Infer schema from sample data

        Returns:
            Processing statistics
        """
        self.stats["start_time"] = time.time()
        self.logger.info("pipeline_started", file_count=len(file_paths), table_name=table_name, fast_mode=self.fast_mode)

        try:
            # Ultra-fast mode: Use DuckDB direct JSON reading
            if self.fast_mode:
                self._process_files_ultra_fast(file_paths, table_name)
            else:
                # Infer schema if requested
                schema = None
                if infer_schema:
                    schema = self._infer_schema_from_files(file_paths[:5])  # Sample first 5 files

                # Use parallel processing if enabled and multiple files
                if self.parallel and len(file_paths) > 1:
                    self._process_files_parallel(file_paths, table_name)
                else:
                    self._process_files_sequential(file_paths, table_name)

            self.stats["end_time"] = time.time()
            self.stats["files_processed"] = len(file_paths)
            self.stats["duration_seconds"] = self.stats["end_time"] - self.stats["start_time"]

            self.logger.info("pipeline_completed", stats=self.stats)

            return self.stats

        except Exception as e:
            self.logger.error("pipeline_failed", error=str(e))
            raise
    
    def _process_files_ultra_fast(self, file_paths: List[Path], table_name: str) -> None:
        """Memory-efficient fast processing using temp files."""
        from concurrent.futures import ProcessPoolExecutor, as_completed
        import tempfile
        import os
        
        self.logger.info("ultra_fast_mode", method="streaming_parallel")
        
        output_file = self.config.storage.parquet_path / f"{table_name}.parquet"
        temp_dir = self.config.storage.cache_path / "temp_parquet"
        temp_dir.mkdir(exist_ok=True)
        
        try:
            self.logger.info("parallel_streaming_processing", files=len(file_paths), workers=self.max_workers)
            
            # Create temp file paths
            temp_files = []
            worker_args = []
            for i, fp in enumerate(file_paths):
                temp_file = temp_dir / f"temp_{i}_{os.getpid()}.parquet"
                worker_args.append((fp, temp_file, self.config.processing.batch_size))
                temp_files.append(temp_file)
            
            # Process files in parallel, each writes to temp parquet
            with ProcessPoolExecutor(max_workers=self.max_workers) as executor:
                future_to_idx = {executor.submit(_process_file_streaming_worker, args): i for i, args in enumerate(worker_args)}
                
                completed_files = []
                for future in as_completed(future_to_idx):
                    try:
                        temp_file = future.result()
                        if temp_file.exists():
                            completed_files.append(temp_file)
                            # Get record count
                            df_info = pl.read_parquet(temp_file)
                            self.stats["records_read"] += len(df_info)
                            del df_info  # Free memory
                    except Exception as e:
                        idx = future_to_idx[future]
                        self.logger.error("file_processing_failed", file=str(file_paths[idx]), error=str(e))
            
            if not completed_files:
                self.logger.warning("no_data_processed")
                return
            
            
            # Use ProcessPoolExecutor for true parallelism (no GIL)
            with ProcessPoolExecutor(max_workers=self.max_workers) as executor:
                # Submit all files
                future_to_file = {executor.submit(process_single_file, fp): fp for fp in file_paths}
                
                dfs = []
                for future in as_completed(future_to_file):
                    try:
                        df = future.result()
                        dfs.append(df)
                        self.stats["records_read"] += len(df)
                    except Exception as e:
                        file_path = future_to_file[future]
                        self.logger.error("file_processing_failed", file=str(file_path), error=str(e))
            
            self.logger.info("merging_temp_files", count=len(completed_files))
            
            # Read and merge temp files one at a time (memory efficient)
            combined_df = None
            for temp_file in completed_files:
                df = pl.read_parquet(temp_file)
                
                if combined_df is None:
                    combined_df = df
                else:
                    # Schema alignment
                    all_cols = set(combined_df.columns) | set(df.columns)
                    for col in all_cols:
                        if col not in combined_df.columns:
                            combined_df = combined_df.with_columns(pl.lit(None).alias(col))
                        if col not in df.columns:
                            df = df.with_columns(pl.lit(None).alias(col))
                    df = df.select(combined_df.columns)
                    combined_df = pl.concat([combined_df, df], how="vertical")
                
                # Clean up temp file immediately
                temp_file.unlink()
            
            if combined_df is None:
                return
            
            self.stats["records_flattened"] = len(combined_df)
            
            # Append to existing if present
            if output_file.exists():
                existing = pl.read_parquet(output_file)
                # Schema align
                for col in combined_df.columns:
                    if col not in existing.columns:
                        existing = existing.with_columns(pl.lit(None).alias(col))
                for col in existing.columns:
                    if col not in combined_df.columns:
                        combined_df = combined_df.with_columns(pl.lit(None).alias(col))
                combined_df = combined_df.select(existing.columns)
                combined_df = pl.concat([existing, combined_df], how="vertical")
            
            # Write final parquet
            combined_df.write_parquet(
                output_file,
                compression=self.config.storage.compression,
                row_group_size=self.config.storage.row_group_size,
            )
            
            self.stats["records_written"] = len(combined_df)
            self.logger.info("ultra_fast_complete", total_records=len(combined_df))
            
        except Exception as e:
            self.logger.error("ultra_fast_failed", error=str(e), traceback=True)
            # Fallback to standard processing
            self.logger.warning("falling_back_to_standard_processing")
            self.fast_mode = False
            if self.parallel and len(file_paths) > 1:
                self._process_files_parallel(file_paths, table_name)
            else:
                self._process_files_sequential(file_paths, table_name)
    
    def _process_files_parallel(self, file_paths: List[Path], table_name: str) -> None:
        """Process files in parallel using ThreadPoolExecutor."""
        self.logger.info("parallel_processing_started", workers=self.max_workers)
        
        # Process files in parallel, each producing a temp parquet file
        temp_files = []
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [
                executor.submit(self._process_single_file_to_parquet, fp, f"{table_name}_temp_{i}")
                for i, fp in enumerate(file_paths)
            ]
            
            for future in futures:
                temp_file, stats = future.result()
                if temp_file:
                    temp_files.append(temp_file)
                    self.stats["records_read"] += stats["records_read"]
                    self.stats["records_flattened"] += stats["records_flattened"]
        
        # Merge all temp parquet files into final file
        if temp_files:
            self._merge_parquet_files(temp_files, table_name)
            self.stats["records_written"] = self.stats["records_flattened"]
            
            # Clean up temp files
            for tf in temp_files:
                try:
                    tf.unlink()
                except Exception as e:
                    self.logger.warning("temp_file_cleanup_failed", file=str(tf), error=str(e))
    
    def _process_files_sequential(self, file_paths: List[Path], table_name: str) -> None:
        """Process files sequentially with bulk accumulation."""
        all_records = []
        write_threshold = 50_000  # Accumulate before writing
        
        for file_path in file_paths:
            self.logger.info("processing_file", file=str(file_path))
            reader = JSONReader(file_path, batch_size=self.config.processing.batch_size)
            
            for batch in reader.stream_batches():
                self.stats["records_read"] += len(batch)
                
                # Flatten batch
                flattened = self.flattener.flatten_batch(batch)
                self.stats["records_flattened"] += len(flattened)
                
                # Normalize
                normalized = [normalize_field_names(record) for record in flattened]
                all_records.extend(normalized)
                
                # Write when threshold reached
                if len(all_records) >= write_threshold:
                    self._write_bulk_optimized(all_records, table_name)
                    self.stats["records_written"] += len(all_records)
                    all_records = []
        
        # Write remaining records
        if all_records:
            self._write_bulk_optimized(all_records, table_name)
            self.stats["records_written"] += len(all_records)
    
    def _write_bulk_optimized(self, records: List[Dict[str, Any]], table_name: str) -> None:
        """Write records in bulk with optimized append."""
        if not records:
            return
        
        output_file = self.config.storage.parquet_path / f"{table_name}.parquet"
        
        # Create new dataframe
        new_df = pl.DataFrame(records)
        
        # Handle append
        if output_file.exists():
            # Read existing and concat in one operation
            existing_df = pl.read_parquet(output_file)
            
            # Schema alignment
            all_cols = list(set(existing_df.columns) | set(new_df.columns))
            for col in all_cols:
                if col not in existing_df.columns:
                    existing_df = existing_df.with_columns(pl.lit(None).alias(col))
                if col not in new_df.columns:
                    new_df = new_df.with_columns(pl.lit(None).alias(col))
            
            new_df = new_df.select(existing_df.columns)
            combined_df = pl.concat([existing_df, new_df], how="vertical")
        else:
            combined_df = new_df
        
        # Write in one operation
        combined_df.write_parquet(
            output_file,
            compression=self.config.storage.compression,
            row_group_size=self.config.storage.row_group_size,
        )
        
        self.logger.info("bulk_write_complete", records=len(records), total=len(combined_df))
    
    def _process_single_file_to_parquet(
        self, file_path: Path, temp_name: str
    ) -> tuple[Optional[Path], Dict[str, int]]:
        """Process a single file and write to temp parquet."""
        stats = {"records_read": 0, "records_flattened": 0}
        
        try:
            reader = JSONReader(file_path)
            all_records = []
            
            for batch in reader.stream_batches():
                stats["records_read"] += len(batch)
                flattened = self.flattener.flatten_batch(batch)
                stats["records_flattened"] += len(flattened)
                normalized = [normalize_field_names(record) for record in flattened]
                all_records.extend(normalized)
            
            if all_records:
                temp_file = self.config.storage.parquet_path / f"{temp_name}.parquet"
                df = pl.DataFrame(all_records)
                df.write_parquet(temp_file, compression=self.config.storage.compression)
                return temp_file, stats
            
        except Exception as e:
            self.logger.error("file_processing_failed", file=str(file_path), error=str(e))
        
        return None, stats
    
    def _merge_parquet_files(self, parquet_files: List[Path], table_name: str) -> None:
        """Merge multiple parquet files into one (or partitioned dataset)."""
        self.logger.info("merging_parquet_files", count=len(parquet_files))
        
        # Read all temp files
        dfs = [pl.read_parquet(f) for f in parquet_files]
        
        # Check if output exists (single file or partitioned directory)
        output_file = self.config.storage.parquet_path / f"{table_name}.parquet"
        output_dir = self.config.storage.parquet_path / table_name
        
        if output_file.exists():
            existing_df = pl.read_parquet(output_file)
            dfs.insert(0, existing_df)
        elif output_dir.exists() and self.config.storage.partition_by:
            # Read existing partitioned data
            existing_df = pl.read_parquet(output_dir)
            dfs.insert(0, existing_df)
        
        # Align schemas
        if len(dfs) > 1:
            all_cols = set()
            for df in dfs:
                all_cols.update(df.columns)
            
            aligned_dfs = []
            for df in dfs:
                for col in all_cols:
                    if col not in df.columns:
                        df = df.with_columns(pl.lit(None).alias(col))
                aligned_dfs.append(df.select(sorted(all_cols)))
            
            combined = pl.concat(aligned_dfs, how="vertical")
        else:
            combined = dfs[0]
        
        # Write using ParquetWriter (handles partitioning automatically)
        self.parquet_writer.write_batch(
            combined.to_dicts(),
            table_name=table_name,
            append=False,  # We already merged existing data above
        )
        
        self.logger.info("merge_complete", total_records=len(combined))

    def _process_batch(
        self,
        batch: List[Dict[str, Any]],
        table_name: str,
        batch_num: int,
    ) -> None:
        """
        Process a single batch of records (legacy method for compatibility).

        Args:
            batch: List of records
            table_name: Table name
            batch_num: Batch number for logging
        """
        self.logger.debug("processing_batch", batch_num=batch_num, size=len(batch))

        try:
            self.stats["records_read"] += len(batch)

            # Flatten records
            flattened = self.flattener.flatten_batch(batch)
            self.stats["records_flattened"] += len(flattened)

            # Normalize field names
            normalized = [normalize_field_names(record) for record in flattened]
            
            # Add to buffer instead of immediate write
            self._batch_buffer.extend(normalized)
            
            # Flush buffer when it reaches threshold
            if len(self._batch_buffer) >= 50_000:
                self._flush_buffer(table_name)

        except Exception as e:
            self.stats["errors"] += 1
            self.logger.error("batch_processing_failed", batch_num=batch_num, error=str(e))

            if not self.config.validation.skip_invalid_records:
                raise
    
    def _flush_buffer(self, table_name: str) -> None:
        """Flush accumulated batch buffer to disk."""
        if not self._batch_buffer:
            return
        
        self._write_bulk_optimized(self._batch_buffer, table_name)
        self.stats["records_written"] += len(self._batch_buffer)
        self._batch_buffer = []

    def _infer_schema_from_files(self, file_paths: List[Path]) -> Dict[str, str]:
        """Infer schema from sample files."""
        sample_records = []

        for file_path in file_paths[:5]:  # Sample first 5 files
            reader = JSONReader(file_path)
            try:
                records = reader.read_all()
                sample_records.extend(records[:100])  # Take first 100 from each

                if len(sample_records) >= 1000:
                    break
            except Exception as e:
                self.logger.warning("schema_inference_file_failed", file=str(file_path), error=str(e))

        if sample_records:
            schema = self.schema_inferrer.infer_from_records(sample_records)
            self.logger.info("schema_inferred", field_count=len(schema))
            return schema

        return {}

    def create_duckdb_tables(
        self,
        database_path: Optional[Path] = None,
    ) -> DuckDBEngine:
        """
        Create DuckDB tables from Parquet files.

        Args:
            database_path: Path for persistent database (None = in-memory)

        Returns:
            DuckDB engine instance
        """
        engine = DuckDBEngine(
            database_path=database_path,
            memory_limit=self.config.duckdb.memory_limit,
            threads=self.config.duckdb.threads,
        )

        # Find all parquet directories
        parquet_path = self.config.storage.parquet_path

        for table_dir in parquet_path.iterdir():
            if table_dir.is_dir():
                table_name = table_dir.name
                engine.create_table_from_parquet(table_name, table_dir, view=True)

        # Also check for individual parquet files
        for parquet_file in parquet_path.glob("*.parquet"):
            table_name = parquet_file.stem
            engine.create_table_from_parquet(table_name, parquet_file, view=True)

        self.logger.info("duckdb_tables_created", tables=engine.list_tables())

        return engine

    def setup_materialized_views(
        self,
        engine: DuckDBEngine,
        view_definitions: Dict[str, str],
    ) -> MaterializedViewManager:
        """
        Setup materialized views for common queries.

        Args:
            engine: DuckDB engine
            view_definitions: Dictionary mapping view names to SQL

        Returns:
            Materialized view manager
        """
        manager = MaterializedViewManager(engine)

        for view_name, sql in view_definitions.items():
            manager.register_view(view_name, sql)

        manager.create_all()

        self.logger.info("materialized_views_created", count=len(view_definitions))

        return manager


class IncrementalPipeline(Pipeline):
    """Pipeline with incremental processing support."""

    def __init__(self, config: EngineConfig, checkpoint_dir: Path, parallel: bool = True, max_workers: int = 4, fast_mode: bool = False):
        """
        Initialize incremental pipeline.

        Args:
            config: Engine configuration
            checkpoint_dir: Directory for checkpoints
            parallel: Enable parallel processing
            max_workers: Maximum parallel workers
            fast_mode: Use ultra-fast mode
        """
        super().__init__(config, parallel=parallel, max_workers=max_workers, fast_mode=fast_mode)
        self.checkpoint_dir = checkpoint_dir
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.processed_files: set = self._load_checkpoint()

    def _load_checkpoint(self) -> set:
        """Load checkpoint of processed files."""
        checkpoint_file = self.checkpoint_dir / "processed_files.txt"

        if checkpoint_file.exists():
            with open(checkpoint_file, "r") as f:
                files = {line.strip() for line in f if line.strip()}
            self.logger.info("checkpoint_loaded", file_count=len(files))
            return files

        return set()

    def _save_checkpoint(self, file_path: Path) -> None:
        """Save checkpoint after processing file."""
        checkpoint_file = self.checkpoint_dir / "processed_files.txt"

        with open(checkpoint_file, "a") as f:
            f.write(f"{file_path}\n")

    def process_new_files(self, directory: Path, pattern: str = "*.json") -> Dict[str, Any]:
        """
        Process only new files that haven't been processed.

        Args:
            directory: Directory containing JSON files
            pattern: File pattern to match

        Returns:
            Processing statistics
        """
        all_files = list(directory.glob(pattern))
        new_files = [f for f in all_files if str(f) not in self.processed_files]

        self.logger.info(
            "incremental_processing",
            total_files=len(all_files),
            new_files=len(new_files),
        )

        if not new_files:
            self.logger.info("no_new_files")
            return {"files_processed": 0}

        # Process new files
        stats = self.process_json_files(new_files)

        # Update checkpoint
        for file_path in new_files:
            self._save_checkpoint(file_path)

        return stats
