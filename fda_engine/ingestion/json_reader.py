"""JSON data ingestion and parsing."""

import json
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import ijson
import orjson
import structlog

logger = structlog.get_logger()


class JSONReader:
    """Memory-efficient JSON file reader with streaming support."""

    def __init__(
        self,
        file_path: Path,
        streaming: bool = True,
        batch_size: int = 10_000,
    ):
        """
        Initialize JSON reader.

        Args:
            file_path: Path to JSON file
            streaming: Use streaming parser for large files
            batch_size: Number of records to read at once
        """
        self.file_path = file_path
        self.streaming = streaming
        self.batch_size = batch_size
        self.logger = logger.bind(file=str(file_path))

    def read_all(self) -> List[Dict[str, Any]]:
        """
        Read entire JSON file into memory using fast orjson.

        Returns:
            List of records

        Raises:
            ValueError: If file cannot be parsed
        """
        try:
            # Use orjson for 2-3x faster parsing than standard json
            with open(self.file_path, "rb") as f:
                data = orjson.loads(f.read())

            # Handle FDA format with "results" array
            if isinstance(data, dict) and "results" in data:
                results = data["results"]
                if isinstance(results, list):
                    records = results
                else:
                    records = [data]
            # Handle single object
            elif isinstance(data, dict):
                records = [data]
            # Handle array of objects
            elif isinstance(data, list):
                records = data
            else:
                raise ValueError(f"Unexpected JSON type: {type(data)}")

            self.logger.info("read_complete", record_count=len(records))
            return records

        except Exception as e:
            self.logger.error("read_failed", error=str(e))
            raise ValueError(f"Failed to read JSON file: {e}") from e

    def stream_records(self) -> Iterator[Dict[str, Any]]:
        """
        Stream records from JSON file one at a time.

        Yields:
            Individual records

        Raises:
            ValueError: If file cannot be parsed
        """
        try:
            with open(self.file_path, "rb") as f:
                # Try to parse as FDA format with "results" array
                try:
                    parser = ijson.items(f, "results.item")
                    count = 0

                    for record in parser:
                        if isinstance(record, dict):
                            count += 1
                            yield record
                        else:
                            self.logger.warning("skipped_non_dict", type=type(record).__name__)

                    if count > 0:
                        self.logger.info("stream_complete", record_count=count)
                        return

                except (ijson.JSONError, StopIteration):
                    # Reset file pointer and try standard array format
                    f.seek(0)
                    
                # Attempt to parse as array of objects
                parser = ijson.items(f, "item")
                count = 0

                for record in parser:
                    if isinstance(record, dict):
                        count += 1
                        yield record
                    else:
                        self.logger.warning("skipped_non_dict", type=type(record).__name__)

            self.logger.info("stream_complete", record_count=count)

        except ijson.JSONError as e:
            # Fallback: try parsing as single object
            self.logger.warning("stream_failed_trying_full_read", error=str(e))
            records = self.read_all()
            for record in records:
                yield record

    def stream_batches(self) -> Iterator[List[Dict[str, Any]]]:
        """
        Stream records in batches using fast bulk read + chunking.
        Much faster than ijson line-by-line streaming.

        Yields:
            Batches of records

        Raises:
            ValueError: If file cannot be parsed
        """
        # Fast bulk read with orjson (2-3x faster than ijson streaming)
        all_records = self.read_all()
        
        # Yield in batches
        batch_num = 0
        for i in range(0, len(all_records), self.batch_size):
            batch = all_records[i:i + self.batch_size]
            batch_num += 1
            self.logger.debug("yielding_batch", batch_num=batch_num, size=len(batch))
            yield batch


class MultiFileReader:
    """Reader for multiple JSON files."""

    def __init__(
        self,
        file_paths: List[Path],
        batch_size: int = 10_000,
        parallel: bool = False,
    ):
        """
        Initialize multi-file reader.

        Args:
            file_paths: List of JSON file paths
            batch_size: Batch size for reading
            parallel: Enable parallel reading (future enhancement)
        """
        self.file_paths = file_paths
        self.batch_size = batch_size
        self.parallel = parallel
        self.logger = logger.bind(file_count=len(file_paths))

    def stream_all_records(self) -> Iterator[Dict[str, Any]]:
        """
        Stream records from all files sequentially.

        Yields:
            Individual records from all files
        """
        for file_path in self.file_paths:
            self.logger.info("reading_file", file=str(file_path))
            reader = JSONReader(file_path, batch_size=self.batch_size)

            try:
                for record in reader.stream_records():
                    yield record
            except Exception as e:
                self.logger.error("file_read_failed", file=str(file_path), error=str(e))
                # Continue with next file
                continue

    def stream_all_batches(self) -> Iterator[List[Dict[str, Any]]]:
        """
        Stream batches from all files.

        Yields:
            Batches of records from all files
        """
        for file_path in self.file_paths:
            self.logger.info("reading_file", file=str(file_path))
            reader = JSONReader(file_path, batch_size=self.batch_size)

            try:
                for batch in reader.stream_batches():
                    yield batch
            except Exception as e:
                self.logger.error("file_read_failed", file=str(file_path), error=str(e))
                continue


class SchemaInferrer:
    """Infer schema from JSON data."""

    def __init__(self, sample_size: int = 1000):
        """
        Initialize schema inferrer.

        Args:
            sample_size: Number of records to sample for schema inference
        """
        self.sample_size = sample_size
        self.logger = logger

    def infer_from_records(self, records: List[Dict[str, Any]]) -> Dict[str, str]:
        """
        Infer schema from a list of records.

        Args:
            records: List of JSON records

        Returns:
            Dictionary mapping field names to inferred types
        """
        schema: Dict[str, set] = {}

        # Sample records for inference
        sample = records[: min(len(records), self.sample_size)]

        for record in sample:
            self._process_record(record, schema)

        # Resolve types
        resolved_schema = {}
        for field, types in schema.items():
            resolved_schema[field] = self._resolve_type(types)

        self.logger.info("schema_inferred", field_count=len(resolved_schema))
        return resolved_schema

    def _process_record(
        self,
        record: Dict[str, Any],
        schema: Dict[str, set],
        prefix: str = "",
    ) -> None:
        """Recursively process record to build schema."""
        for key, value in record.items():
            field_name = f"{prefix}.{key}" if prefix else key

            if field_name not in schema:
                schema[field_name] = set()

            if value is None:
                schema[field_name].add("null")
            elif isinstance(value, bool):
                schema[field_name].add("boolean")
            elif isinstance(value, int):
                schema[field_name].add("integer")
            elif isinstance(value, float):
                schema[field_name].add("float")
            elif isinstance(value, str):
                schema[field_name].add("string")
            elif isinstance(value, dict):
                schema[field_name].add("object")
                # Recurse into nested object
                self._process_record(value, schema, field_name)
            elif isinstance(value, list):
                schema[field_name].add("array")
                # Process array elements if not empty
                if value:
                    first_elem = value[0]
                    if isinstance(first_elem, dict):
                        self._process_record(first_elem, schema, field_name)

    def _resolve_type(self, types: set) -> str:
        """
        Resolve final type from set of observed types.

        Args:
            types: Set of observed types

        Returns:
            Resolved type string
        """
        # Remove null for type resolution
        non_null_types = types - {"null"}

        if not non_null_types:
            return "string"  # Default to string if only null

        # Type precedence: float > integer > string > boolean
        if "float" in non_null_types:
            return "float"
        elif "integer" in non_null_types:
            return "integer"
        elif "string" in non_null_types:
            return "string"
        elif "boolean" in non_null_types:
            return "boolean"
        elif "array" in non_null_types:
            return "array"
        elif "object" in non_null_types:
            return "object"

        return "string"  # Fallback
