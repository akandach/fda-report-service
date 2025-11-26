"""JSON flattening utilities for nested structures."""

from typing import Any, Dict, List, Optional, Union

import structlog

logger = structlog.get_logger()


class JSONFlattener:
    """Flatten nested JSON structures."""

    def __init__(
        self,
        separator: str = ".",
        max_depth: int = 10,
        array_handling: str = "explode",
        preserve_arrays: Optional[List[str]] = None,
    ):
        """
        Initialize JSON flattener.

        Args:
            separator: Separator for nested keys (default: ".")
            max_depth: Maximum nesting depth to flatten
            array_handling: How to handle arrays - "explode", "json_string", or "skip"
            preserve_arrays: List of field paths to keep as arrays
        """
        self.separator = separator
        self.max_depth = max_depth
        self.array_handling = array_handling
        self.preserve_arrays = set(preserve_arrays or [])
        self.logger = logger

    def flatten(self, data: Dict[str, Any]) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Flatten a nested JSON object.

        Args:
            data: Nested JSON object

        Returns:
            Flattened dictionary or list of dictionaries (if arrays exploded)
        """
        if self.array_handling == "explode":
            # Check if exploding will create multiple rows
            results = self._flatten_with_explode(data)
            return results if len(results) > 1 else results[0]
        else:
            result: Dict[str, Any] = {}
            self._flatten_recursive(data, result)
            return result

    def _flatten_recursive(
        self,
        data: Any,
        result: Dict[str, Any],
        parent_key: str = "",
        depth: int = 0,
    ) -> None:
        """
        Recursively flatten nested structure.

        Args:
            data: Current data to flatten
            result: Result dictionary to populate
            parent_key: Parent key prefix
            depth: Current nesting depth
        """
        if depth > self.max_depth:
            # Max depth reached, store as-is
            result[parent_key] = data
            return

        if isinstance(data, dict):
            for key, value in data.items():
                new_key = f"{parent_key}{self.separator}{key}" if parent_key else key
                self._flatten_recursive(value, result, new_key, depth + 1)

        elif isinstance(data, list):
            # Check if this path should be preserved
            if parent_key in self.preserve_arrays:
                result[parent_key] = data
            elif self.array_handling == "json_string":
                import json

                result[parent_key] = json.dumps(data)
            elif self.array_handling == "skip":
                pass  # Skip arrays
            else:
                # For explode mode in recursive call, just take first item
                if data:
                    self._flatten_recursive(data[0], result, parent_key, depth + 1)
                else:
                    result[parent_key] = None

        else:
            # Primitive value
            result[parent_key] = data

    def _flatten_with_explode(
        self,
        data: Dict[str, Any],
        parent_key: str = "",
        depth: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Flatten with array explosion (creates multiple rows).

        Args:
            data: Data to flatten
            parent_key: Parent key prefix
            depth: Current depth

        Returns:
            List of flattened records
        """
        if depth > self.max_depth:
            return [{parent_key: data}]

        if isinstance(data, dict):
            # Check for arrays that need explosion
            array_fields = [
                (k, v)
                for k, v in data.items()
                if isinstance(v, list)
                and v
                and k not in self.preserve_arrays
                and isinstance(v[0], dict)
            ]

            if array_fields:
                # Explode the first array field
                array_key, array_value = array_fields[0]
                results = []

                # Create a row for each array element
                for item in array_value:
                    # Copy non-array fields
                    base_data = {k: v for k, v in data.items() if k != array_key}

                    # Flatten the array item
                    new_key = f"{parent_key}{self.separator}{array_key}" if parent_key else array_key
                    flattened_item: Dict[str, Any] = {}
                    self._flatten_recursive(item, flattened_item, new_key, depth + 1)

                    # Flatten the base data
                    flattened_base: Dict[str, Any] = {}
                    self._flatten_recursive(base_data, flattened_base, parent_key, depth)

                    # Combine
                    combined = {**flattened_base, **flattened_item}
                    results.append(combined)

                return results
            else:
                # No arrays to explode, flatten normally
                result: Dict[str, Any] = {}
                self._flatten_recursive(data, result, parent_key, depth)
                return [result]

        elif isinstance(data, list):
            # List at top level - explode each item
            all_results = []
            for item in data:
                item_results = self._flatten_with_explode(item, parent_key, depth)
                all_results.extend(item_results)
            return all_results if all_results else [{}]

        else:
            # Primitive value
            return [{parent_key: data}] if parent_key else [{"value": data}]

    def flatten_batch(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Flatten a batch of records.

        Args:
            records: List of nested JSON records

        Returns:
            List of flattened records (may be more than input if arrays exploded)
        """
        if not records:
            return []
        
        # For large batches, use parallel processing
        if len(records) > 10_000 and self.array_handling != "explode":
            # Import here to avoid circular dependency
            from concurrent.futures import ThreadPoolExecutor
            import multiprocessing
            
            # Split into chunks
            chunk_size = len(records) // multiprocessing.cpu_count() + 1
            chunks = [records[i:i + chunk_size] for i in range(0, len(records), chunk_size)]
            
            # Process chunks in parallel
            all_flattened = []
            with ThreadPoolExecutor(max_workers=multiprocessing.cpu_count()) as executor:
                results = executor.map(self._flatten_chunk, chunks)
                for chunk_result in results:
                    all_flattened.extend(chunk_result)
            
            return all_flattened
        else:
            # Standard processing for smaller batches or explode mode
            return self._flatten_chunk(records)
    
    def _flatten_chunk(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Flatten a chunk of records."""
        all_flattened = []
        exploded_count = 0

        for record in records:
            flattened = self.flatten(record)

            if isinstance(flattened, list):
                all_flattened.extend(flattened)
                if len(flattened) > 1:
                    exploded_count += 1
            else:
                all_flattened.append(flattened)

        if exploded_count > 0:
            self.logger.debug(
                "chunk_flattened",
                input_count=len(records),
                output_count=len(all_flattened),
                exploded_records=exploded_count,
            )

        return all_flattened


class NestedArrayHandler:
    """Handle nested arrays by creating separate tables."""

    def __init__(self, parent_id_field: str = "record_id"):
        """
        Initialize nested array handler.

        Args:
            parent_id_field: Field name for parent record ID
        """
        self.parent_id_field = parent_id_field
        self.logger = logger

    def extract_arrays(
        self,
        record: Dict[str, Any],
        record_id: str,
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Extract arrays into separate tables.

        Args:
            record: Source record
            record_id: Unique ID for the parent record

        Returns:
            Dictionary mapping table names to list of records
        """
        extracted: Dict[str, List[Dict[str, Any]]] = {}
        self._extract_recursive(record, record_id, extracted)
        return extracted

    def _extract_recursive(
        self,
        data: Any,
        parent_id: str,
        extracted: Dict[str, List[Dict[str, Any]]],
        path: str = "",
    ) -> None:
        """Recursively extract arrays."""
        if isinstance(data, dict):
            for key, value in data.items():
                new_path = f"{path}_{key}" if path else key
                self._extract_recursive(value, parent_id, extracted, new_path)

        elif isinstance(data, list):
            if not data:
                return

            # Create table for this array
            table_name = f"{path}_items" if path else "items"

            if table_name not in extracted:
                extracted[table_name] = []

            # Add each array element
            for idx, item in enumerate(data):
                if isinstance(item, dict):
                    record = {
                        self.parent_id_field: parent_id,
                        "array_index": idx,
                        **item,
                    }
                    extracted[table_name].append(record)
                else:
                    # Primitive value in array
                    record = {
                        self.parent_id_field: parent_id,
                        "array_index": idx,
                        "value": item,
                    }
                    extracted[table_name].append(record)


def normalize_field_names(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize field names to be database-friendly.

    Args:
        data: Dictionary with potentially problematic field names

    Returns:
        Dictionary with normalized field names
    """
    normalized = {}

    for key, value in data.items():
        # Convert to lowercase and replace special chars
        clean_key = key.lower().replace(" ", "_").replace("-", "_").replace(".", "_")

        # Remove non-alphanumeric characters except underscore
        clean_key = "".join(c for c in clean_key if c.isalnum() or c == "_")

        # Ensure doesn't start with number
        if clean_key and clean_key[0].isdigit():
            clean_key = f"col_{clean_key}"

        # Handle duplicates
        original_key = clean_key
        counter = 1
        while clean_key in normalized:
            clean_key = f"{original_key}_{counter}"
            counter += 1

        normalized[clean_key] = value

    return normalized
