"""Metrics collection for monitoring."""

import time
from typing import Dict, Optional

from prometheus_client import Counter, Gauge, Histogram, start_http_server
import structlog

logger = structlog.get_logger()


class Metrics:
    """Application metrics collector."""

    def __init__(self, enable_prometheus: bool = True, port: int = 9090):
        """
        Initialize metrics collector.

        Args:
            enable_prometheus: Enable Prometheus metrics endpoint
            port: Port for Prometheus metrics endpoint
        """
        self.enable_prometheus = enable_prometheus
        self.port = port

        # Define metrics
        self.records_processed = Counter(
            "fda_records_processed_total",
            "Total number of records processed",
            ["table"],
        )

        self.records_failed = Counter(
            "fda_records_failed_total",
            "Total number of failed records",
            ["table", "error_type"],
        )

        self.processing_duration = Histogram(
            "fda_processing_duration_seconds",
            "Time spent processing batches",
            ["operation"],
            buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0],
        )

        self.query_duration = Histogram(
            "fda_query_duration_seconds",
            "Query execution time",
            ["query_type"],
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0],
        )

        self.active_pipelines = Gauge(
            "fda_active_pipelines",
            "Number of active pipeline instances",
        )

        self.parquet_files_written = Counter(
            "fda_parquet_files_written_total",
            "Number of Parquet files written",
        )

        self.cache_hits = Counter(
            "fda_cache_hits_total",
            "Number of cache hits",
        )

        self.cache_misses = Counter(
            "fda_cache_misses_total",
            "Number of cache misses",
        )

        # Start Prometheus server if enabled
        if self.enable_prometheus:
            try:
                start_http_server(port)
                logger.info("prometheus_server_started", port=port)
            except Exception as e:
                logger.warning("prometheus_server_failed", port=port, error=str(e))

    def record_processed(self, table: str, count: int = 1) -> None:
        """Record successfully processed records."""
        self.records_processed.labels(table=table).inc(count)

    def record_failed(self, table: str, error_type: str, count: int = 1) -> None:
        """Record failed records."""
        self.records_failed.labels(table=table, error_type=error_type).inc(count)

    def observe_processing_time(self, operation: str, duration: float) -> None:
        """Record processing time."""
        self.processing_duration.labels(operation=operation).observe(duration)

    def observe_query_time(self, query_type: str, duration: float) -> None:
        """Record query execution time."""
        self.query_duration.labels(query_type=query_type).observe(duration)

    def increment_active_pipelines(self) -> None:
        """Increment active pipeline count."""
        self.active_pipelines.inc()

    def decrement_active_pipelines(self) -> None:
        """Decrement active pipeline count."""
        self.active_pipelines.dec()

    def increment_parquet_files(self) -> None:
        """Increment parquet files written counter."""
        self.parquet_files_written.inc()

    def record_cache_hit(self) -> None:
        """Record cache hit."""
        self.cache_hits.inc()

    def record_cache_miss(self) -> None:
        """Record cache miss."""
        self.cache_misses.inc()


class PerformanceMonitor:
    """Monitor and log performance metrics."""

    def __init__(self, metrics: Optional[Metrics] = None):
        """
        Initialize performance monitor.

        Args:
            metrics: Optional metrics collector
        """
        self.metrics = metrics
        self.logger = logger

    def track_operation(self, operation_name: str):
        """
        Context manager to track operation duration.

        Args:
            operation_name: Name of the operation

        Usage:
            with monitor.track_operation("batch_processing"):
                process_batch()
        """
        return OperationTracker(operation_name, self.metrics, self.logger)


class OperationTracker:
    """Context manager for tracking operation duration."""

    def __init__(
        self,
        operation_name: str,
        metrics: Optional[Metrics],
        logger: structlog.BoundLogger,
    ):
        """Initialize operation tracker."""
        self.operation_name = operation_name
        self.metrics = metrics
        self.logger = logger
        self.start_time = None
        self.duration = None

    def __enter__(self):
        """Start tracking."""
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Stop tracking and record metrics."""
        self.duration = time.time() - self.start_time

        self.logger.info(
            "operation_completed",
            operation=self.operation_name,
            duration_seconds=self.duration,
            success=exc_type is None,
        )

        if self.metrics:
            self.metrics.observe_processing_time(self.operation_name, self.duration)
