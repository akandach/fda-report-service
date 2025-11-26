"""Utility functions."""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict


def generate_record_id(record: Dict[str, Any], fields: list[str] = None) -> str:
    """
    Generate a unique ID for a record.

    Args:
        record: Record dictionary
        fields: Fields to use for ID generation (None = all fields)

    Returns:
        Unique hash ID
    """
    if fields:
        data = {k: record.get(k) for k in fields if k in record}
    else:
        data = record

    json_str = json.dumps(data, sort_keys=True)
    return hashlib.sha256(json_str.encode()).hexdigest()[:16]


def estimate_file_size(file_path: Path) -> Dict[str, Any]:
    """
    Get file size information.

    Args:
        file_path: Path to file

    Returns:
        Dictionary with size information
    """
    size_bytes = file_path.stat().st_size

    return {
        "bytes": size_bytes,
        "kb": size_bytes / 1024,
        "mb": size_bytes / (1024 * 1024),
        "gb": size_bytes / (1024 * 1024 * 1024),
    }


def format_duration(seconds: float) -> str:
    """
    Format duration in human-readable format.

    Args:
        seconds: Duration in seconds

    Returns:
        Formatted string
    """
    if seconds < 60:
        return f"{seconds:.2f}s"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.2f}m"
    else:
        hours = seconds / 3600
        return f"{hours:.2f}h"


def format_bytes(bytes_value: int) -> str:
    """
    Format bytes in human-readable format.

    Args:
        bytes_value: Number of bytes

    Returns:
        Formatted string
    """
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if bytes_value < 1024:
            return f"{bytes_value:.2f} {unit}"
        bytes_value /= 1024
    return f"{bytes_value:.2f} PB"
