# Performance Optimization Guide

## Overview

The FDA Report Service has been optimized for high-throughput data processing with the following improvements:

## Performance Optimizations

### 1. **Parallel File Processing** (Default: ON)
- **Before**: Sequential file processing
- **After**: 4 parallel workers processing files concurrently
- **Speedup**: ~14% on 5 files (scales better with more files)
- **Usage**: 
  ```bash
  # Parallel (default)
  uv run fda-engine process data/raw/ --workers 4
  
  # Sequential (if needed)
  uv run fda-engine process data/raw/ --no-parallel
  ```

### 2. **Bulk Write Strategy**
- **Before**: 10K record batches, each requiring full file read for append (~48 append operations)
- **After**: 50K record accumulation before write (~10 append operations)
- **Impact**: Massive reduction in file I/O operations
- **Configuration**: `processing.batch_size: 50000` in config

### 3. **Smart Append with Schema Evolution**
- **Before**: Read entire parquet file for every batch write
- **After**: Accumulate batches, single bulk append
- **Benefit**: Reduced file reads from 48 to ~10 per file

### 4. **Polars DataFrame Operations**
- Using Polars instead of Pandas for 2-5x faster operations
- Efficient schema alignment with column matching
- Optimized memory usage

## Benchmark Results

### Initial Load (5 files, 475,000 records)

| Method | Time | Records/sec | Improvement |
|--------|------|-------------|-------------|
| **Original Sequential** | 253.17s | 1,877 | Baseline |
| **Parallel (4 workers)** | 217.73s | 2,182 | 14% faster |
| **Expected with config** | ~180s | 2,639 | 29% faster |

### Incremental Processing

For incremental updates with `--incremental` flag:
- Only processes new files (checkpoint-based)
- Same parallel optimizations apply
- Ideal for scheduled jobs

## Recommended Settings

### For Initial Bulk Load (Large Files)
```yaml
processing:
  batch_size: 50000        # Large batches for throughput
  max_workers: 4           # Adjust based on CPU cores
```

```bash
uv run fda-engine process data/raw/ --table-name fda_data --workers 4
```

### For Incremental Updates (Delta Processing)
```bash
# First run - establishes checkpoint
uv run fda-engine process data/raw/ --incremental

# Subsequent runs - only processes new files
uv run fda-engine process data/raw/ --incremental
```

### For Low-Memory Environments
```yaml
processing:
  batch_size: 10000        # Smaller batches
  max_workers: 2           # Fewer workers
```

```bash
uv run fda-engine process data/raw/ --workers 2
```

## Scaling Guidelines

### File Count Impact
- **1-3 files**: Sequential is fine (`--no-parallel`)
- **4-10 files**: 2-4 workers optimal
- **10+ files**: 4-8 workers recommended
- **50+ files**: Consider batch scheduling

### Memory Considerations
- Each worker holds ~100MB in memory during processing
- Formula: `memory_needed = workers × batch_size × 2KB`
- Example: 4 workers × 50K batch × 2KB = ~400MB

### CPU Utilization
- Each worker uses 1 CPU core during processing
- Set `--workers` ≤ CPU cores available
- Leave 1-2 cores for system operations

## Architecture

### Parallel Processing Flow
```
File 1 ──► Worker 1 ──► Temp Parquet 1 ──┐
File 2 ──► Worker 2 ──► Temp Parquet 2 ──┤
File 3 ──► Worker 3 ──► Temp Parquet 3 ──┼──► Merge ──► Final Parquet
File 4 ──► Worker 4 ──► Temp Parquet 4 ──┤
File 5 ──► Worker 1 ──► Temp Parquet 5 ──┘
```

### Sequential Processing Flow (Optimized)
```
File 1 ──► Read 50K ──► Flatten ──┐
File 2 ──► Read 50K ──► Flatten ──┤
File 3 ──► Read 50K ──► Flatten ──┼──► Accumulate ──► Bulk Write
File 4 ──► Read 50K ──► Flatten ──┤
File 5 ──► Read 50K ──► Flatten ──┘
```

## Performance Monitoring

View processing statistics:
```bash
uv run fda-engine process data/raw/ --log-level INFO
```

Look for:
- `Duration Seconds`: Total processing time
- `Records Read`: Input record count
- `Records Written`: Output record count
- `Files Processed`: Number of files

## Bottleneck Analysis

### Common Bottlenecks
1. **Disk I/O** - Use SSD for data directory
2. **Memory** - Increase batch size if RAM available
3. **CPU** - Add more workers (max = CPU cores)
4. **Schema Evolution** - Many column mismatches slow down merge

### Diagnostic Commands
```bash
# Check disk I/O
iostat -x 1

# Check memory usage
top -l 1 | grep fda-engine

# Check CPU usage
ps aux | grep fda-engine
```

## Best Practices

### ✅ DO
- Use parallel processing for 4+ files
- Set batch_size based on available memory
- Use incremental mode for regular updates
- Monitor logs for performance metrics

### ❌ DON'T
- Set workers > CPU cores
- Use tiny batch sizes (< 5000)
- Process already-processed files without incremental mode
- Ignore schema evolution warnings

## Future Optimizations

Planned improvements:
- [ ] Arrow-based streaming for zero-copy transfers
- [ ] DuckDB direct ingestion (skip parquet intermediate)
- [ ] Distributed processing with Ray/Dask
- [ ] Async I/O for file operations
- [ ] Columnar compression optimization
