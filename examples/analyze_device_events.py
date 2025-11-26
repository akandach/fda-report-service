"""
Analyze FDA Device Events Data
Run: uv run python examples/analyze_device_events.py
"""

from pathlib import Path
from fda_engine.query import DuckDBEngine

def main():
    db_path = Path("fda.db")
    if not db_path.exists():
        print("❌ Database not found. Run: uv run fda-engine create-tables --database fda.db")
        return
    
    engine = DuckDBEngine(database_path=db_path)
    
    print("=" * 80)
    print("FDA DEVICE EVENTS DATA ANALYSIS")
    print("=" * 80)
    
    # Total records
    print("\n📊 DATASET OVERVIEW")
    print("-" * 80)
    result = engine.execute_query("SELECT COUNT(*) as total FROM device_events").fetchall()
    total = result[0][0]
    print(f"Total Records: {total:,}")
    
    # Event types
    print("\n🔍 EVENT TYPES")
    print("-" * 80)
    query = """
        SELECT 
            event_type,
            COUNT(*) as count,
            ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) as percentage
        FROM device_events
        WHERE event_type IS NOT NULL
        GROUP BY event_type
        ORDER BY count DESC
    """
    results = engine.execute_query(query).fetchall()
    for row in results:
        print(f"  {row[0]:<20} {row[1]:>6,} ({row[2]:>5.1f}%)")
    
    # Event locations
    print("\n📍 EVENT LOCATIONS")
    print("-" * 80)
    query = """
        SELECT 
            CASE 
                WHEN event_location IS NULL OR event_location = '' THEN 'Not Specified'
                ELSE event_location 
            END as location,
            COUNT(*) as count
        FROM device_events
        GROUP BY location
        ORDER BY count DESC
        LIMIT 10
    """
    results = engine.execute_query(query).fetchall()
    for row in results:
        print(f"  {row[0]:<40} {row[1]:>6,}")
    
    # Reports by date
    print("\n📅 RECENT REPORTS")
    print("-" * 80)
    query = """
        SELECT 
            date_received,
            COUNT(*) as reports
        FROM device_events
        WHERE date_received IS NOT NULL
        GROUP BY date_received
        ORDER BY date_received DESC
        LIMIT 10
    """
    results = engine.execute_query(query).fetchall()
    for row in results:
        # Parse date: YYYYMMDD -> YYYY-MM-DD
        date_str = row[0]
        if len(date_str) == 8:
            formatted = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"
        else:
            formatted = date_str
        print(f"  {formatted:<12} {row[1]:>6,} reports")
    
    # Available columns
    print("\n📋 DATA FIELDS (first 30)")
    print("-" * 80)
    query = """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = 'device_events'
        ORDER BY column_name
        LIMIT 30
    """
    results = engine.execute_query(query).fetchall()
    cols = [row[0] for row in results]
    for i in range(0, len(cols), 3):
        row = cols[i:i+3]
        print("  " + " | ".join(f"{col:<25}" for col in row))
    
    # Sample queries
    print("\n" + "=" * 80)
    print("SAMPLE QUERIES")
    print("=" * 80)
    
    print("""
# Count by event type
uv run fda-engine query "SELECT event_type, COUNT(*) FROM device_events GROUP BY event_type" --database fda.db

# Reports in a date range  
uv run fda-engine query "SELECT * FROM device_events WHERE date_received BETWEEN '20250701' AND '20250710' LIMIT 100" --database fda.db

# Export to CSV
uv run fda-engine query "SELECT * FROM device_events WHERE event_type = 'Injury'" --database fda.db --output injuries.csv

# Find specific locations
uv run fda-engine query "SELECT * FROM device_events WHERE event_location LIKE '%HOSPITAL%' LIMIT 100" --database fda.db
    """)
    
    print("\n✅ Analysis complete!\n")

if __name__ == "__main__":
    main()
