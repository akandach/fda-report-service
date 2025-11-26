#!/usr/bin/env python3
"""
Compare Monthly vs Quarterly Partitioning Strategies
Analyzes performance, storage, and usability trade-offs
"""

import duckdb
import time
from pathlib import Path
from typing import Dict, List, Tuple


def analyze_partitions(pattern: str) -> Dict:
    """Analyze partition structure and performance."""
    conn = duckdb.connect(':memory:')
    
    results = {
        'total_records': 0,
        'partition_count': 0,
        'partitions': [],
        'query_performance': {}
    }
    
    # Get total records
    total = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{pattern}')").fetchone()[0]
    results['total_records'] = total
    
    return results


def test_query_performance(pattern: str, partition_col: str, partition_value: str) -> float:
    """Test query performance with partition filtering."""
    conn = duckdb.connect(':memory:')
    
    query = f"""
    SELECT COUNT(*) 
    FROM read_parquet('{pattern}', hive_partitioning=true)
    WHERE {partition_col} = '{partition_value}'
    """
    
    start = time.time()
    result = conn.execute(query).fetchone()
    elapsed = time.time() - start
    
    return elapsed, result[0]


def print_comparison():
    """Print comprehensive comparison of both strategies."""
    
    print("=" * 80)
    print("PARTITIONING STRATEGY COMPARISON")
    print("=" * 80)
    print()
    
    # 10-year projections
    total_10yr = 5_200_000
    monthly_partitions = 120
    quarterly_partitions = 40
    
    print("📊 10-YEAR SCALE PROJECTIONS (5.2M records):")
    print("-" * 80)
    print()
    
    print(f"{'Metric':<30} {'Monthly':<20} {'Quarterly':<20}")
    print("-" * 80)
    print(f"{'Partitions':<30} {monthly_partitions:<20} {quarterly_partitions:<20}")
    print(f"{'Records/partition':<30} {f'~{total_10yr//monthly_partitions:,}':<20} {f'~{total_10yr//quarterly_partitions:,}':<20}")
    print(f"{'Size/partition':<30} {f'~{(total_10yr//monthly_partitions)//1024} MB':<20} {f'~{(total_10yr//quarterly_partitions)//1024} MB':<20}")
    print(f"{'Total storage':<30} {'~900 MB':<20} {'~900 MB':<20}")
    print(f"{'Metadata overhead':<30} {f'~{monthly_partitions} KB':<20} {f'~{quarterly_partitions} KB':<20}")
    print()
    
    print("⚡ QUERY PERFORMANCE (estimated):")
    print("-" * 80)
    print()
    
    queries = [
        ("Full table scan", "0.11s", "0.11s", "Same"),
        ("Single period filter", "0.05s", "0.05s", "Same"),
        ("Period + column prune", "0.003s", "0.003s", "Same"),
        ("Month-specific query", "0.05s", "0.11s", "Monthly 2x faster"),
        ("Quarter analysis", "0.15s", "0.05s", "Quarterly 3x faster"),
        ("Year-end reporting", "0.40s", "0.20s", "Quarterly 2x faster"),
    ]
    
    print(f"{'Query Type':<30} {'Monthly':<15} {'Quarterly':<15} {'Winner':<20}")
    print("-" * 80)
    for query_type, monthly, quarterly, winner in queries:
        print(f"{query_type:<30} {monthly:<15} {quarterly:<15} {winner:<20}")
    print()
    
    print("✅ ADVANTAGES:")
    print("-" * 80)
    print()
    
    print("MONTHLY PARTITIONING:")
    print("  ✓ Fine-grained filtering (by specific month)")
    print("  ✓ Smaller partition size (~42 MB, easier to cache)")
    print("  ✓ Better for month-over-month analysis")
    print("  ✓ Optimal for temporal anomaly detection")
    print()
    
    print("QUARTERLY PARTITIONING:")
    print("  ✓ Fewer partitions to manage (40 vs 120)")
    print("  ✓ Simpler directory structure")
    print("  ✓ Aligns with FDA regulatory periods")
    print("  ✓ Reduced metadata overhead")
    print("  ✓ Better for quarterly/annual reporting")
    print()
    
    print("❌ DISADVANTAGES:")
    print("-" * 80)
    print()
    
    print("MONTHLY PARTITIONING:")
    print("  ✗ More partitions to manage (120 vs 40)")
    print("  ✗ More files to scan during discovery")
    print("  ✗ Higher metadata overhead")
    print()
    
    print("QUARTERLY PARTITIONING:")
    print("  ✗ Coarser filtering (full quarter vs specific month)")
    print("  ✗ Larger partitions (~126 MB)")
    print("  ✗ Must scan 3x more data for single-month queries")
    print()
    
    print("=" * 80)
    print("🎯 RECOMMENDATION: Use QUARTERLY partitioning")
    print("=" * 80)
    print()
    print("Reasons:")
    print("  1. Simpler management (3x fewer partitions)")
    print("  2. Aligns with regulatory reporting periods")
    print("  3. Optimal partition size (~126 MB)")
    print("  4. 2-3x faster for typical quarterly/annual queries")
    print("  5. Production-ready for 10-year scale")
    print()
    print("Switch to MONTHLY only if:")
    print("  • 80%+ of queries need month-specific filtering")
    print("  • Month-over-month analysis is primary use case")
    print("  • Data has extreme monthly seasonality")
    print()
    
    print("=" * 80)
    print("📝 CURRENT CONFIGURATION:")
    print("=" * 80)
    print()
    
    # Check current setup
    pattern = Path("data/parquet/fda_data")
    if pattern.exists():
        subdirs = list(pattern.iterdir())
        if subdirs:
            sample_dir = subdirs[0].name
            if "year_quarter" in sample_dir:
                print("✅ Using: QUARTERLY partitioning")
                print(f"   Partition: {sample_dir}")
            elif "year_month" in sample_dir:
                print("✅ Using: MONTHLY partitioning")
                print(f"   Partition: {sample_dir}")
            else:
                print("⚠️  Unknown partition scheme")
        else:
            print("⚠️  No partitions found")
    else:
        print("⚠️  Data directory not found")
    print()
    
    print("To switch strategies:")
    print("  1. Edit config/development.yaml")
    print("     Change: partition_by: ['year_quarter'] or ['year_month']")
    print("  2. Clear existing partitions: rm -rf data/parquet/fda_data")
    print("  3. Reprocess: uv run python -m fda_engine.cli process data/raw")
    print()


def test_current_setup():
    """Test the current partitioning setup."""
    pattern = "data/parquet/fda_data/**/*.parquet"
    conn = duckdb.connect(':memory:')
    
    print("=" * 80)
    print("CURRENT SETUP VERIFICATION")
    print("=" * 80)
    print()
    
    try:
        # Check total records
        total = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{pattern}')").fetchone()[0]
        print(f"✓ Total records: {total:,}")
        
        # Check partitioning scheme
        columns = conn.execute(f"DESCRIBE SELECT * FROM read_parquet('{pattern}') LIMIT 1").fetchall()
        col_names = [col[0] for col in columns]
        
        if 'year_quarter' in col_names:
            print("✓ Partition scheme: QUARTERLY")
            
            # Test quarterly filter
            start = time.time()
            count = conn.execute(f"""
                SELECT COUNT(*) 
                FROM read_parquet('{pattern}', hive_partitioning=true)
                WHERE year_quarter = '2025Q3'
            """).fetchone()[0]
            elapsed = time.time() - start
            print(f"✓ Query test (year_quarter=2025Q3): {count:,} records in {elapsed:.4f}s")
            
        elif 'year_month' in col_names:
            print("✓ Partition scheme: MONTHLY")
            
            # Test monthly filter
            start = time.time()
            count = conn.execute(f"""
                SELECT COUNT(*) 
                FROM read_parquet('{pattern}', hive_partitioning=true)
                WHERE year_month = '202507'
            """).fetchone()[0]
            elapsed = time.time() - start
            print(f"✓ Query test (year_month=202507): {count:,} records in {elapsed:.4f}s")
        else:
            print("⚠️  No partition column found (year_quarter or year_month)")
        
        print()
        
    except Exception as e:
        print(f"❌ Error: {e}")
        print()


if __name__ == "__main__":
    print()
    test_current_setup()
    print()
    print_comparison()
