"""Configuration models for the FDA aggregation engine."""

from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class StorageConfig(BaseModel):
    """Storage configuration."""

    raw_data_path: Path = Field(default=Path("data/raw"))
    parquet_path: Path = Field(default=Path("data/parquet"))
    parquet_pattern: str = Field(default="**/*.parquet")  # Glob pattern for recursive partition scanning
    cache_path: Path = Field(default=Path("data/cache"))
    partition_by: List[str] = Field(default=["year", "month"])
    compression: str = Field(default="snappy")
    row_group_size: int = Field(default=100_000)


class ProcessingConfig(BaseModel):
    """Data processing configuration."""

    batch_size: int = Field(default=10_000, ge=100)
    max_workers: int = Field(default=4, ge=1)
    flatten_depth: int = Field(default=10, ge=1)
    array_handling: str = Field(default="explode")  # explode, json_string, skip
    enable_deduplication: bool = Field(default=True)
    chunk_size_mb: int = Field(default=100, ge=10)


class DuckDBConfig(BaseModel):
    """DuckDB configuration."""

    memory_limit: str = Field(default="4GB")
    threads: int = Field(default=4, ge=1)
    enable_object_cache: bool = Field(default=True)
    temp_directory: Optional[Path] = Field(default=None)
    max_memory: str = Field(default="8GB")
    enable_profiling: bool = Field(default=False)


class CacheConfig(BaseModel):
    """Cache configuration."""

    enabled: bool = Field(default=True)
    ttl_seconds: int = Field(default=3600, ge=0)
    max_size_mb: int = Field(default=1024, ge=100)
    eviction_policy: str = Field(default="lru")  # lru, fifo, lfu
    materialized_views: List[str] = Field(default_factory=list)
    refresh_interval_hours: int = Field(default=24, ge=1)


class MonitoringConfig(BaseModel):
    """Monitoring and logging configuration."""

    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json")  # json, console
    log_file: Optional[Path] = Field(default=Path("logs/fda_engine.log"))
    enable_metrics: bool = Field(default=True)
    metrics_port: int = Field(default=9090, ge=1024, le=65535)
    enable_profiling: bool = Field(default=False)


class RetryConfig(BaseModel):
    """Retry and resilience configuration."""

    max_retries: int = Field(default=3, ge=0)
    retry_delay_seconds: int = Field(default=1, ge=0)
    exponential_backoff: bool = Field(default=True)
    timeout_seconds: int = Field(default=300, ge=1)


class ValidationConfig(BaseModel):
    """Data validation configuration."""

    strict_mode: bool = Field(default=False)
    skip_invalid_records: bool = Field(default=True)
    max_error_rate: float = Field(default=0.05, ge=0.0, le=1.0)
    required_fields: List[str] = Field(default_factory=list)
    schema_evolution: bool = Field(default=True)


class EngineConfig(BaseSettings):
    """Main engine configuration."""

    model_config = SettingsConfigDict(
        env_prefix="FDA_ENGINE_",
        env_nested_delimiter="__",
        case_sensitive=False,
    )

    # Application info
    app_name: str = Field(default="fda-aggregation-engine")
    environment: str = Field(default="development")  # development, staging, production

    # Component configurations
    storage: StorageConfig = Field(default_factory=StorageConfig)
    processing: ProcessingConfig = Field(default_factory=ProcessingConfig)
    duckdb: DuckDBConfig = Field(default_factory=DuckDBConfig)
    cache: CacheConfig = Field(default_factory=CacheConfig)
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)
    retry: RetryConfig = Field(default_factory=RetryConfig)
    validation: ValidationConfig = Field(default_factory=ValidationConfig)

    # Feature flags
    enable_parallel_processing: bool = Field(default=True)
    enable_checkpointing: bool = Field(default=True)
    enable_compression: bool = Field(default=True)

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        """Validate environment value."""
        allowed = {"development", "staging", "production"}
        if v not in allowed:
            raise ValueError(f"Environment must be one of {allowed}")
        return v

    def create_directories(self) -> None:
        """Create necessary directories if they don't exist."""
        for path in [
            self.storage.raw_data_path,
            self.storage.parquet_path,
            self.storage.cache_path,
        ]:
            path.mkdir(parents=True, exist_ok=True)

        if self.monitoring.log_file:
            self.monitoring.log_file.parent.mkdir(parents=True, exist_ok=True)

        if self.duckdb.temp_directory:
            self.duckdb.temp_directory.mkdir(parents=True, exist_ok=True)


class SchemaField(BaseModel):
    """Schema field definition."""

    name: str
    type: str
    nullable: bool = True
    description: Optional[str] = None
    nested: bool = False


class DatasetSchema(BaseModel):
    """Dataset schema definition."""

    name: str
    version: str
    fields: List[SchemaField]
    primary_key: Optional[List[str]] = None
    partition_keys: Optional[List[str]] = None
    metadata: Dict[str, str] = Field(default_factory=dict)
