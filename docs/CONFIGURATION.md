# Configuration Guide

## Configuration Priority

The system uses a **layered configuration approach** with the following priority (highest to lowest):

1. **Environment Variables** (`.env` files) - Highest priority
2. **YAML Config Files** (`config/*.yaml`)
3. **Pydantic Defaults** - Lowest priority

This means:
- Environment variables override YAML settings
- YAML settings override code defaults
- You can mix both approaches

## Quick Start

### Option 1: Use YAML Only (Recommended for Development)

```bash
# Uses config/development.yaml automatically
uv run fda-engine info

# Use specific config file
uv run fda-engine --config config/production.yaml process data/raw/

# Use environment-specific config
uv run fda-engine --env production process data/raw/
```

### Option 2: Use .env Files (Recommended for Production)

```bash
# 1. Copy example file
cp .env.example .env

# 2. Edit .env with your settings
vim .env

# 3. Run (automatically loads .env)
uv run fda-engine process data/raw/
```

### Option 3: Mix Both (Maximum Flexibility)

```bash
# Use YAML as base, override with .env
# Priority: .env > config/production.yaml > defaults
uv run fda-engine --env production process data/raw/
```

## Configuration Files

### YAML Files (Primary Config)

Located in `config/` directory:

- **`development.yaml`** - Development environment
- **`production.yaml`** - Production environment
- **`{custom}.yaml`** - Custom configurations

Example `config/development.yaml`:
```yaml
environment: development

storage:
  raw_data_path: data/raw
  parquet_path: data/parquet
  partition_by: [year, month]
  compression: snappy

processing:
  batch_size: 10000
  max_workers: 4
  array_handling: explode

duckdb:
  memory_limit: 4GB
  threads: 4
```

### Environment Files (.env)

Located in project root:

- **`.env.example`** - Template (commit to git)
- **`.env`** - Local overrides (DO NOT commit)
- **`.env.development`** - Development overrides
- **`.env.production`** - Production overrides
- **`.env.local`** - Local machine overrides (DO NOT commit)

Example `.env`:
```bash
FDA_ENGINE_ENVIRONMENT=development
FDA_ENGINE_STORAGE__PARQUET_PATH=/custom/path/parquet
FDA_ENGINE_PROCESSING__BATCH_SIZE=20000
FDA_ENGINE_DUCKDB__MEMORY_LIMIT=8GB
```

## Environment Variable Naming

Convert YAML keys to environment variables:

```yaml
# YAML
storage:
  parquet_path: data/parquet
  
# Environment Variable
FDA_ENGINE_STORAGE__PARQUET_PATH=data/parquet
```

Rules:
1. Prefix with `FDA_ENGINE_`
2. Replace dots (`.`) with double underscores (`__`)
3. Uppercase all letters
4. Arrays: comma-separated values

Examples:
```bash
# Simple values
FDA_ENGINE_ENVIRONMENT=production
FDA_ENGINE_PROCESSING__BATCH_SIZE=50000

# Nested values
FDA_ENGINE_STORAGE__RAW_DATA_PATH=/data/raw
FDA_ENGINE_DUCKDB__MEMORY_LIMIT=32GB

# Arrays (comma-separated)
FDA_ENGINE_STORAGE__PARTITION_BY=year,month,day

# Booleans
FDA_ENGINE_CACHE__ENABLED=true
FDA_ENGINE_VALIDATION__STRICT_MODE=false
```

## Configuration Sections

### Storage Configuration

```yaml
storage:
  raw_data_path: data/raw           # Input JSON files
  parquet_path: data/parquet        # Output Parquet files
  cache_path: data/cache            # Cache and checkpoints
  partition_by: [year, month]       # Partition columns
  compression: snappy               # snappy, gzip, zstd
  row_group_size: 100000           # Rows per group
```

### Processing Configuration

```yaml
processing:
  batch_size: 10000                    # Records per batch
  max_workers: 4                       # Parallel workers
  flatten_depth: 10                    # Max nesting depth
  array_handling: explode              # explode, json_string, skip
  enable_deduplication: true           # Remove duplicates
  chunk_size_mb: 100                   # Chunk size in MB
```

### DuckDB Configuration

```yaml
duckdb:
  memory_limit: 4GB                    # Memory limit
  threads: 4                           # CPU threads
  enable_object_cache: true            # Enable caching
  max_memory: 8GB                      # Max memory
  enable_profiling: false              # Query profiling
  temp_directory: null                 # Temp directory
```

### Cache Configuration

```yaml
cache:
  enabled: true                        # Enable caching
  ttl_seconds: 3600                    # Cache TTL
  max_size_mb: 1024                    # Max cache size
  eviction_policy: lru                 # lru, fifo, lfu
  materialized_views: []               # Pre-defined views
  refresh_interval_hours: 24           # Refresh interval
```

### Monitoring Configuration

```yaml
monitoring:
  log_level: INFO                      # DEBUG, INFO, WARNING, ERROR
  log_format: json                     # json, console
  log_file: logs/fda_engine.log       # Log file path
  enable_metrics: true                 # Prometheus metrics
  metrics_port: 9090                   # Metrics endpoint port
  enable_profiling: false              # Performance profiling
```

### Validation Configuration

```yaml
validation:
  strict_mode: false                   # Fail on any error
  skip_invalid_records: true           # Skip bad records
  max_error_rate: 0.05                 # Max 5% error rate
  required_fields: []                  # Required field names
  schema_evolution: true               # Allow schema changes
```

## Usage Examples

### 1. Development with YAML

```bash
# Default development config
uv run fda-engine process data/raw/

# Custom YAML file
uv run fda-engine --config my-config.yaml process data/raw/
```

### 2. Production with Environment Variables

```bash
# Set environment
export FDA_ENGINE_ENVIRONMENT=production
export FDA_ENGINE_STORAGE__PARQUET_PATH=/data/parquet
export FDA_ENGINE_DUCKDB__MEMORY_LIMIT=32GB

# Run
uv run fda-engine process /data/raw/
```

### 3. Using .env File

```bash
# Create .env from example
cp .env.example .env

# Edit .env
nano .env

# Run (automatically loads .env)
uv run fda-engine process data/raw/
```

### 4. Docker with Environment Variables

```dockerfile
# docker-compose.yml
services:
  fda-engine:
    environment:
      - FDA_ENGINE_ENVIRONMENT=production
      - FDA_ENGINE_STORAGE__RAW_DATA_PATH=/data/raw
      - FDA_ENGINE_DUCKDB__MEMORY_LIMIT=16GB
```

### 5. Python API

```python
from fda_engine.models import load_config
from fda_engine.orchestration import Pipeline

# Load from YAML + .env
config = load_config(env="development")

# Load from specific file
config = load_config(config_file=Path("my-config.yaml"))

# Load from environment only
config = load_config()

# Use config
pipeline = Pipeline(config)
```

## Configuration Best Practices

### Development
- Use `config/development.yaml` for base settings
- Use `.env` or `.env.development` for local overrides
- Set `log_format: console` for readable logs
- Use lower `batch_size` to iterate faster

### Production
- Use `config/production.yaml` for base settings
- Use `.env.production` for environment-specific overrides
- Set `log_format: json` for structured logging
- Enable metrics and profiling
- Use strict validation

### Security
```bash
# ✅ DO commit to git
config/*.yaml
.env.example

# ❌ DO NOT commit to git
.env
.env.local
.env.production (if contains secrets)
```

## Troubleshooting

### Configuration Not Loading

```bash
# Check which config is being used
uv run fda-engine info

# Verify environment variables
env | grep FDA_ENGINE

# Test config loading
uv run python -c "from fda_engine.models import load_config; c = load_config(); print(c)"
```

### Environment Variables Not Working

```bash
# Ensure .env file is in project root
ls -la .env

# Load .env manually
export $(cat .env | xargs)

# Verify variable format
# ✅ Correct: FDA_ENGINE_STORAGE__PARQUET_PATH
# ❌ Wrong: FDA_ENGINE_STORAGE.PARQUET_PATH
```

### YAML Syntax Errors

```bash
# Validate YAML
python -c "import yaml; yaml.safe_load(open('config/development.yaml'))"
```

## Reference

### Full Configuration Schema

See `fda_engine/models/config.py` for complete Pydantic models.

### Environment Variable List

See `.env.example` for all available environment variables.

### Default Values

All configuration sections have sensible defaults defined in Pydantic models.
