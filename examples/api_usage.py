"""
Example API Usage - FastAPI Client Examples
"""

import requests
import json
from typing import Optional

BASE_URL = "http://localhost:8000/api/v1"


def check_health():
    """Check API health status"""
    response = requests.get(f"{BASE_URL}/health")
    print("=== Health Check ===")
    print(json.dumps(response.json(), indent=2))
    print()


def list_tables():
    """List available database tables"""
    response = requests.get(f"{BASE_URL}/tables")
    print("=== Available Tables ===")
    print(json.dumps(response.json(), indent=2))
    print()


def query_device_events(event_type: Optional[str] = None, limit: int = 10):
    """Query device events with filters"""
    params = {"limit": limit}
    if event_type:
        params["event_type"] = event_type
    
    response = requests.get(f"{BASE_URL}/device-events", params=params)
    data = response.json()
    
    print(f"=== Device Events ({event_type or 'All'}) ===")
    print(f"Total: {data['total']}")
    print(f"Showing {len(data['results'])} results:\n")
    
    for event in data['results'][:5]:
        print(f"  Report: {event.get('report_number')}")
        print(f"  Date: {event.get('date_received')}")
        print(f"  Type: {event.get('event_type')}")
        print(f"  Location: {event.get('event_location') or 'N/A'}")
        print()


def get_statistics():
    """Get device event statistics"""
    response = requests.get(f"{BASE_URL}/device-events/stats")
    stats = response.json()
    
    print("=== Device Event Statistics ===")
    print(f"Total Reports: {stats['total_reports']}")
    print()
    
    print("Event Types:")
    for event_type, count in stats['event_types'].items():
        print(f"  {event_type}: {count}")
    print()
    
    print("Top 5 Locations:")
    for loc in stats['top_locations'][:5]:
        print(f"  {loc['location']}: {loc['count']}")
    print()


def search_by_manufacturer(manufacturer: str, limit: int = 10):
    """Search events by manufacturer"""
    params = {
        "manufacturer_name": manufacturer,
        "limit": limit
    }
    
    response = requests.get(f"{BASE_URL}/device-events", params=params)
    data = response.json()
    
    print(f"=== Events from '{manufacturer}' ===")
    print(f"Total: {data['total']}")
    print(f"Showing {len(data['results'])} results")
    print()


def get_drug_reports(medicinal_product: str):
    """Get report count for a specific drug"""
    params = {"medicinal_product": medicinal_product}
    
    response = requests.get(f"{BASE_URL}/analytics/drug-reports", params=params)
    
    if response.status_code == 404:
        print(f"=== Drug Reports: {medicinal_product} ===")
        print(response.json()['detail'])
        print()
        return
    
    data = response.json()
    print(f"=== Drug Reports: {medicinal_product} ===")
    print(f"Total Reports: {data['total_reports']}")
    print(f"Unique Safety Reports: {data['unique_safety_reports']}")
    print()


def detect_signals(medicinal_product: str, min_count: int = 3):
    """Detect adverse event signals for a drug"""
    params = {
        "medicinal_product": medicinal_product,
        "min_report_count": min_count,
        "limit": 20
    }
    
    response = requests.get(f"{BASE_URL}/analytics/signal-detection", params=params)
    
    if response.status_code == 404:
        print(f"=== Signal Detection: {medicinal_product} ===")
        print(response.json()['detail'])
        print()
        return
    
    data = response.json()
    print(f"=== Signal Detection: {medicinal_product} ===")
    print(f"Total Reports: {data['total_reports']}")
    print(f"Unique Reactions: {data['unique_reactions']}")
    print()
    
    print("Top Signals:")
    for signal in data['signals'][:10]:
        print(f"  {signal['reaction_term']}: {signal['report_count']} ({signal['percentage']}%)")
    print()


def export_events(event_type: str = "Injury", format: str = "csv", filename: str = "injuries.csv"):
    """Export device events to file"""
    params = {
        "format": format,
        "event_type": event_type,
        "limit": 1000
    }
    
    response = requests.get(f"{BASE_URL}/device-events/export", params=params)
    
    with open(filename, 'wb') as f:
        f.write(response.content)
    
    print(f"=== Exported {event_type} Events ===")
    print(f"Format: {format}")
    print(f"File: {filename}")
    print(f"Size: {len(response.content)} bytes")
    print()


def main():
    """Run all examples"""
    print("FDA Report Service - API Examples\n")
    print("=" * 60)
    print()
    
    # Health check
    try:
        check_health()
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to API. Make sure the server is running:")
        print("   uv run uvicorn api_server:app --reload")
        return
    
    # List tables
    list_tables()
    
    # Query device events
    query_device_events(limit=5)
    query_device_events(event_type="Injury", limit=5)
    
    # Get statistics
    get_statistics()
    
    # Search by manufacturer (example - may not return results)
    # search_by_manufacturer("Boston", limit=5)
    
    # FAERS Analytics (will show messages if FAERS not loaded)
    print("=== FAERS Analytics Examples ===")
    print("Note: These require FAERS data to be loaded\n")
    
    get_drug_reports("aspirin")
    detect_signals("aspirin", min_count=3)
    
    # Export (commented out to avoid creating files)
    # export_events(event_type="Injury", format="csv", filename="injuries.csv")
    
    print("=" * 60)
    print("✅ All examples completed!")
    print("\nNext steps:")
    print("  1. Explore interactive docs: http://localhost:8000/docs")
    print("  2. Load FAERS data for full analytics capabilities")
    print("  3. Build custom queries for your use case")


if __name__ == "__main__":
    main()
