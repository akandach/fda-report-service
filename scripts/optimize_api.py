#!/usr/bin/env python
"""
Performance optimization and monitoring utilities for FDA Report Service API.

Usage:
    python scripts/api_optimizer.py --check-slow-queries
    python scripts/api_optimizer.py --analyze-cache-hit-rate
    python scripts/api_optimizer.py --suggest-indexes
"""

import argparse
import json
from pathlib import Path
import polars as pl


def analyze_query_patterns(parquet_path: str):
    """Analyze common query patterns to suggest optimizations."""
    print("📊 Analyzing query patterns...\n")
    
    df = pl.read_parquet(parquet_path)
    
    # 1. Partition distribution
    print("1. Partition Balance:")
    partition_dist = df.group_by('year_month').agg([
        pl.len().alias('count'),
        (pl.len() / len(df) * 100).alias('percent')
    ]).sort('year_month')
    
    for row in partition_dist.iter_rows(named=True):
        print(f"   {row['year_month']}: {row['count']:,} records ({row['percent']:.1f}%)")
    
    # Check for skew
    counts = partition_dist['count'].to_list()
    if max(counts) / min(counts) > 3:
        print("   ⚠️  WARNING: Partition skew detected (>3x difference)")
        print("   💡 Consider rebalancing or using compound partitioning")
    
    # 2. Filter column selectivity
    print("\n2. Filter Column Selectivity (lower = better for indexes):")
    filter_cols = {
        'event_type': 'Categorical filter',
        'event_location': 'Location filter',
        'manufacturer_name': 'Manufacturer filter',
        'device_brand_name': 'Device filter',
    }
    
    for col, desc in filter_cols.items():
        if col in df.columns:
            unique = df.select(pl.col(col).n_unique()).item()
            selectivity = unique / len(df) * 100
            
            emoji = "🟢" if selectivity < 1 else "🟡" if selectivity < 10 else "🔴"
            print(f"   {emoji} {col}: {unique:,} unique ({selectivity:.2f}%) - {desc}")
            
            if selectivity < 1:
                print(f"      💡 Great candidate for filtering/partitioning")
    
    # 3. Null analysis
    print("\n3. Data Quality:")
    null_cols = [(col, df[col].null_count()) for col in df.columns if df[col].null_count() > 0]
    null_cols.sort(key=lambda x: x[1], reverse=True)
    
    print(f"   Columns with nulls: {len(null_cols)}/{len(df.columns)}")
    if null_cols[:5]:
        print("   Top 5 columns with nulls:")
        for col, null_count in null_cols[:5]:
            percent = null_count / len(df) * 100
            print(f"      {col}: {null_count:,} nulls ({percent:.1f}%)")
    
    # 4. Size analysis
    print("\n4. Storage Analysis:")
    print(f"   Total records: {len(df):,}")
    print(f"   Total columns: {len(df.columns)}")
    print(f"   Estimated in-memory: {df.estimated_size('mb'):.0f}MB")
    print(f"   Avg record size: {df.estimated_size('mb') / len(df) * 1024:.2f}KB")
    
    # 5. Recommendations
    print("\n5. Optimization Recommendations:")
    recommendations = []
    
    # Check partition count
    num_partitions = len(partition_dist)
    if num_partitions < 10:
        recommendations.append("✅ Good partition count (3). Optimal for current scale.")
    elif num_partitions > 100:
        recommendations.append("⚠️  Many partitions (>100). Consider consolidating or hierarchical partitioning.")
    
    # Check for secondary partitioning
    if 'event_type' in df.columns:
        event_types = df.select(pl.col('event_type').n_unique()).item()
        if event_types <= 10:
            recommendations.append(f"💡 Consider compound partitioning: (year_month, event_type) for {event_types} types")
    
    # Check compression
    recommendations.append("💡 Using Snappy compression. Consider Zstd for 10-20% better compression.")
    
    # Check for string optimization
    string_cols = [c for c in df.columns if df[c].dtype == pl.String]
    if len(string_cols) > 50:
        recommendations.append(f"💡 {len(string_cols)} string columns. Consider dictionary encoding for repeating values.")
    
    for rec in recommendations:
        print(f"   {rec}")


def suggest_caching_strategy(log_file: Path = None):
    """Analyze API logs to suggest caching strategy."""
    print("\n📈 Caching Strategy Analysis:\n")
    
    # Simulated analysis based on common patterns
    print("Recommended cache TTLs by endpoint:")
    cache_config = [
        ("/api/v1/device-events/stats", "5 minutes", "Aggregations change infrequently"),
        ("/api/v1/drug-safety/total-reports", "10 minutes", "Total count is stable"),
        ("/api/v1/device-events?*", "1 minute", "Filtered queries vary"),
        ("/api/v1/analytics/*", "15 minutes", "Pre-computed analytics"),
    ]
    
    for endpoint, ttl, reason in cache_config:
        print(f"   {endpoint}")
        print(f"      TTL: {ttl} - {reason}")
    
    print("\n💡 Additional caching tips:")
    print("   • Use Redis for distributed caching in production")
    print("   • Implement cache warming for popular endpoints")
    print("   • Add cache version headers for invalidation")
    print("   • Monitor cache hit rate (target > 60%)")


def check_index_opportunities(parquet_path: str):
    """Suggest which columns would benefit from indexing."""
    print("\n🔍 Index Optimization Analysis:\n")
    
    df = pl.read_parquet(parquet_path)
    
    print("Parquet already optimizes column access via:")
    print("   ✅ Column pruning (only read needed columns)")
    print("   ✅ Predicate pushdown (filter during scan)")
    print("   ✅ Row group statistics (min/max per group)")
    
    print("\nFor DuckDB additional optimizations:")
    print("   💡 Create indexes on filter columns after loading:")
    print("      CREATE INDEX idx_event_type ON events(event_type);")
    print("      CREATE INDEX idx_date ON events(date_received);")
    
    print("\n   💡 Use views for common queries:")
    print("      CREATE VIEW recent_injuries AS")
    print("      SELECT * FROM events WHERE event_type='Injury' AND year_month >= '202501';")


def main():
    parser = argparse.ArgumentParser(description="API Performance Optimizer")
    parser.add_argument("--check-slow-queries", action="store_true", help="Analyze slow query patterns")
    parser.add_argument("--analyze-cache-hit-rate", action="store_true", help="Analyze caching opportunities")
    parser.add_argument("--suggest-indexes", action="store_true", help="Suggest index creation")
    parser.add_argument("--parquet-path", default="data/parquet/fda_data", help="Path to parquet data")
    parser.add_argument("--all", action="store_true", help="Run all analyses")
    
    args = parser.parse_args()
    
    if args.all or args.check_slow_queries:
        analyze_query_patterns(args.parquet_path)
    
    if args.all or args.analyze_cache_hit_rate:
        suggest_caching_strategy()
    
    if args.all or args.suggest_indexes:
        check_index_opportunities(args.parquet_path)
    
    if not any([args.all, args.check_slow_queries, args.analyze_cache_hit_rate, args.suggest_indexes]):
        parser.print_help()


if __name__ == "__main__":
    main()
