# OpenFDA Data Aggregation Engine - Architecture

## Overview
Enterprise-grade Python aggregation engine for processing large-scale OpenFDA JSON datasets with high performance and reliability.

## System Architecture

### 1. Design Principles
- **Scalability**: Handle millions of JSON records efficiently
- **Performance**: Leverage columnar storage (Parquet) and DuckDB's analytical capabilities
- **Reliability**: Comprehensive error handling, retry logic, and data validation
- **Observability**: Structured logging, metrics, and monitoring
- **Maintainability**: Modular design with clear separation of concerns

### 2. Data Flow Pipeline

```
┌─────────────────┐
│  Raw JSON Files │
│   (Nested)      │
└────────┬────────┘
         │
         ▼
┌─────────────────────────┐
│  JSON Flattener         │
│  - Schema inference     │
│  - Nested array handling│
│  - Type normalization   │
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│  Parquet Converter      │
│  - Partitioned writes   │
│  - Compression (Snappy) │
│  - Batch processing     │
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│  DuckDB Engine          │
│  - External tables      │
│  - Materialized views   │
│  - Query optimization   │
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│  Aggregation Results    │
│  - Cached queries       │
│  - Export capabilities  │
└─────────────────────────┘
```

### 3. Component Architecture

#### A. Data Ingestion Layer
- **JSON Reader**: Streaming JSON parser for large files
- **Schema Detector**: Automatic schema inference from nested JSON
- **Validator**: Data quality checks and validation rules

#### B. Transformation Layer
- **Flattener**: Converts nested JSON to flat structure
  - Strategy: Dot notation for nested objects (`user.address.city`)
  - Arrays: Explode to separate rows with parent reference
  - Configurable depth limits
- **Type Converter**: Ensures consistent data types
- **Deduplicator**: Removes duplicate records

#### C. Storage Layer
- **Parquet Writer**: 
  - Partition strategy: By date/category for optimal query performance
  - Compression: Snappy (balance between speed and size)
  - Row group size: 100K-1M rows based on data characteristics
- **Storage Organization**:
  ```
  data/
  ├── raw/              # Original JSON files
  ├── parquet/          # Converted Parquet files
  │   ├── year=2024/
  │   │   └── month=11/
  │   └── year=2025/
  └── cache/            # Materialized views and query cache
  ```

#### D. Query & Analytics Layer
- **DuckDB Engine**:
  - In-memory analytical processing
  - Read Parquet files directly (zero-copy when possible)
  - Parallel query execution
- **View Manager**:
  - Materialized views for common aggregations
  - Incremental refresh strategy
  - View dependency tracking
- **Cache Manager**:
  - Query result caching (LRU eviction)
  - Configurable TTL
  - Cache warming for common queries

#### E. Orchestration Layer
- **Pipeline Coordinator**: Manages end-to-end workflow
- **Batch Processor**: Handles large datasets in chunks
- **Job Scheduler**: Supports incremental and full refreshes
- **State Manager**: Tracks processing state and checkpoints

#### F. Observability Layer
- **Structured Logging**: JSON logs with correlation IDs
- **Metrics Collection**: 
  - Processing throughput (records/sec)
  - Query performance
  - Storage utilization
  - Error rates
- **Health Checks**: System readiness and liveness probes

### 4. Performance Optimizations

#### JSON Processing
- **Streaming Parser**: Use `ijson` for memory-efficient parsing
- **Parallel Processing**: Multi-process pool for large file sets
- **Batch Size**: Configurable (default: 10,000 records)

#### Parquet Optimization
- **Partitioning Strategy**: 
  - Time-based: year/month/day
  - Category-based: By FDA product category
- **Compression**: Snappy (3x compression, fast decompression)
- **Column Encoding**: Dictionary encoding for low-cardinality columns
- **Statistics**: Min/max/null counts for predicate pushdown

#### DuckDB Optimization
- **Memory Management**: Configure based on available RAM
- **Parallel Execution**: Utilize all CPU cores
- **Projection Pushdown**: Select only needed columns
- **Filter Pushdown**: Apply filters at Parquet read time
- **Join Optimization**: Use hash joins with appropriate build side

#### Caching Strategy
- **Level 1**: In-memory query result cache (1-hour TTL)
- **Level 2**: Materialized views for complex aggregations (daily refresh)
- **Level 3**: Pre-computed summaries (weekly refresh)

### 5. Data Models

#### Flattened Schema Example
```python
# Original nested JSON
{
  "patient": {
    "age": 45,
    "gender": "M",
    "reactions": [
      {"term": "headache", "severity": "moderate"},
      {"term": "nausea", "severity": "mild"}
    ]
  },
  "drug": {
    "name": "DrugX",
    "manufacturer": "PharmaCo"
  }
}

# Flattened to two tables
# Table 1: Patient-Drug (main)
patient_age | patient_gender | drug_name | drug_manufacturer | record_id
45          | M              | DrugX     | PharmaCo          | rec_001

# Table 2: Reactions (exploded)
record_id | reaction_term | reaction_severity
rec_001   | headache      | moderate
rec_001   | nausea        | mild
```

### 6. Error Handling & Resilience

#### Retry Strategy
- Exponential backoff for transient failures
- Maximum 3 retries per batch
- Failed batches logged separately for manual review

#### Data Quality
- Schema validation on ingestion
- Null handling strategies
- Outlier detection for numerical fields
- Referential integrity checks

#### Fault Tolerance
- Checkpointing: Save progress after each batch
- Idempotent operations: Safe to re-run
- Dead letter queue for malformed records
- Graceful degradation on partial failures

### 7. Scalability Considerations

#### Horizontal Scaling
- Partition data by hash/range for distributed processing
- Support for cluster deployment (future: Dask/Ray integration)
- Stateless design for easy replication

#### Vertical Scaling
- Configurable memory limits
- Adaptive batch sizing based on system resources
- Spill-to-disk for large aggregations

### 8. Security & Compliance

- **Data Sanitization**: Remove PII if present
- **Access Control**: File-based permissions
- **Audit Logging**: Track all data transformations
- **Data Lineage**: Maintain provenance information

### 9. Monitoring & Alerting

#### Key Metrics
- Processing latency (p50, p95, p99)
- Throughput (GB/hour)
- Error rate (%)
- Storage growth rate
- Query performance by pattern

#### Alerts
- Processing failures exceeding threshold
- Disk space utilization > 80%
- Query latency degradation
- Data quality issues

### 10. Deployment Strategy

#### Development
```bash
uv sync
uv run python -m fda_engine.pipeline --config dev.yaml
```

#### Production
- Containerized deployment (Docker)
- Environment-based configuration
- Health check endpoints
- Graceful shutdown handling

### 11. Technology Stack

| Component | Technology | Rationale |
|-----------|-----------|-----------|
| Language | Python 3.11+ | Rich ecosystem, good performance |
| JSON Parser | ijson | Streaming, memory-efficient |
| Columnar Store | Parquet | Industry standard, excellent compression |
| Query Engine | DuckDB | Fast, embeddable, Parquet-native |
| Data Processing | Pandas/Polars | Polars for performance-critical paths |
| Orchestration | Custom + Prefect (optional) | Lightweight, flexible |
| Logging | structlog | Structured, fast |
| Config | YAML + Pydantic | Type-safe, validated |
| Testing | pytest | Standard, comprehensive |
| Monitoring | Prometheus + Grafana | Industry standard |

### 12. Future Enhancements

1. **Incremental Processing**: Delta detection for new/updated records
2. **Distributed Computing**: Integration with Dask or Ray for multi-node processing
3. **Real-time Streaming**: Support for streaming data ingestion
4. **ML Integration**: Feature store capabilities for ML pipelines
5. **API Layer**: REST/GraphQL API for query access
6. **Data Catalog**: Metadata management and discovery
7. **CDC Support**: Change data capture for updates
8. **Multi-cloud**: Support for S3, GCS, Azure Blob storage

## Performance Benchmarks (Expected)

| Metric | Target |
|--------|--------|
| JSON Processing | 50K records/sec |
| Parquet Conversion | 100K records/sec |
| Query Performance (simple) | < 100ms |
| Query Performance (complex) | < 2s |
| Storage Compression | 5:1 ratio |
| Memory Usage | < 2GB per 10M records |

## Conclusion

This architecture provides a robust, scalable, and maintainable solution for processing large-scale OpenFDA datasets. The combination of DuckDB's analytical capabilities with Parquet's columnar storage ensures optimal query performance while maintaining enterprise-grade reliability and observability.
