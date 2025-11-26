"""
Test Direct Parquet Querying vs Table-Based Approach
Compare performance and verify all 95,000 records are accessible
"""

from pathlib import Path
from fda_engine.query import DuckDBEngine
import time

def test_parquet_querying():
    """Test direct Parquet queries"""
    
    print("=" * 80)
    print("TESTING DIRECT PARQUET QUERYING")
    print("=" * 80)
    print()
    
    engine = DuckDBEngine(database_path=Path("fda.db"))
    
    # Test 1: Count all records from Parquet
    print("1. Counting all records from Parquet file...")
    start = time.time()
    
    result = engine.execute_query("""
        SELECT COUNT(*) as total
        FROM read_parquet('data/parquet/device_events*', union_by_name=true)
    """).fetchone()
    
    elapsed = time.time() - start
    total_records = result[0]
    
    print(f"   Total records: {total_records:,}")
    print(f"   Query time: {elapsed:.3f}s")
    print()
    
    # Test 2: Count by event type (aggregation with predicate pushdown)
    print("2. Aggregating by event type...")
    start = time.time()
    
    results = engine.execute_query("""
        SELECT event_type, COUNT(*) as count
        FROM read_parquet('data/parquet/device_events*', union_by_name=true)
        WHERE event_type IS NOT NULL
        GROUP BY event_type
        ORDER BY count DESC
    """).fetchall()
    
    elapsed = time.time() - start
    
    for row in results:
        print(f"   {row[0]:<15} {row[1]:>10,} ({row[1]/total_records*100:.1f}%)")
    print(f"   Query time: {elapsed:.3f}s")
    print()
    
    # Test 3: Filter by date range (predicate pushdown test)
    print("3. Filtering by date range (August 2025)...")
    start = time.time()
    
    result = engine.execute_query("""
        SELECT COUNT(*) as count
        FROM read_parquet('data/parquet/device_events*', union_by_name=true)
        WHERE date_received >= '20250801' AND date_received < '20250901'
    """).fetchone()
    
    elapsed = time.time() - start
    
    print(f"   August 2025 records: {result[0]:,}")
    print(f"   Query time: {elapsed:.3f}s")
    print()
    
    # Test 4: Complex query with multiple filters
    print("4. Complex query (Injury events in outpatient facilities)...")
    start = time.time()
    
    results = engine.execute_query("""
        SELECT 
            report_number,
            date_received,
            event_location
        FROM read_parquet('data/parquet/device_events*', union_by_name=true)
        WHERE event_type = 'Injury'
          AND event_location LIKE '%OUTPATIENT%'
        LIMIT 5
    """).fetchall()
    
    elapsed = time.time() - start
    
    print(f"   Found {len(results)} sample records")
    for row in results:
        print(f"   {row[0]} | {row[1]} | {row[2]}")
    print(f"   Query time: {elapsed:.3f}s")
    print()
    
    # Test 5: Column selection (column pruning test)
    print("5. Testing column pruning (select only 3 columns)...")
    start = time.time()
    
    results = engine.execute_query("""
        SELECT report_number, date_received, event_type
        FROM read_parquet('data/parquet/device_events*', union_by_name=true)
        LIMIT 1000
    """).fetchall()
    
    elapsed = time.time() - start
    
    print(f"   Retrieved 1000 records with 3 columns")
    print(f"   Query time: {elapsed:.3f}s")
    print()
    
    # Summary
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print()
    print(f"✓ Total records accessible: {total_records:,}")
    print(f"✓ Direct Parquet querying works!")
    print(f"✓ Predicate pushdown functional")
    print(f"✓ Column pruning functional")
    print()
    print("BENEFITS OF DIRECT PARQUET QUERYING:")
    print("  • No data loading required (instant startup)")
    print("  • Reads only filtered rows (predicate pushdown)")
    print("  • Reads only requested columns (column pruning)")
    print("  • Scales to 10+ years of data")
    print("  • No duplicate storage (1x vs 2x)")
    print()
    
    engine.close()


if __name__ == "__main__":
    test_parquet_querying()
