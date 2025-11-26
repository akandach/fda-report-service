# FDA Report Service - API Guide

## 🚀 FastAPI Server

A production-ready REST API for querying FDA device events and performing drug-event signal detection using FAERS data.

---

## Quick Start

### 1. Install Dependencies

```bash
# Install FastAPI and uvicorn
uv sync
```

### 2. Start the Server

```bash
# Development mode (auto-reload)
uv run uvicorn api_server:app --reload --host 0.0.0.0 --port 8000

# Or directly with Python
uv run python api_server.py

# Production mode
uv run uvicorn api_server:app --host 0.0.0.0 --port 8000 --workers 4
```

### 3. Access API Documentation

Once the server is running:

- **Interactive Docs (Swagger UI)**: http://localhost:8000/docs
- **Alternative Docs (ReDoc)**: http://localhost:8000/redoc
- **OpenAPI Schema**: http://localhost:8000/openapi.json

---

## API Endpoints

### Health & System

#### `GET /api/v1/health`
Check API health status

```bash
curl http://localhost:8000/api/v1/health
```

Response:
```json
{
  "status": "healthy",
  "database_connected": true,
  "database_path": "fda.db",
  "total_tables": 1,
  "config_loaded": true,
  "version": "1.0.0",
  "timestamp": "2025-11-22T14:00:00Z"
}
```

#### `GET /api/v1/tables`
List all available database tables

```bash
curl http://localhost:8000/api/v1/tables
```

---

### Device Events

#### `GET /api/v1/device-events`
Query device event reports with filters

**Parameters:**
- `event_type` - Filter by event type (Injury, Malfunction, Death, Other)
- `date_received_start` - Start date (YYYYMMDD)
- `date_received_end` - End date (YYYYMMDD)
- `event_location` - Location filter
- `manufacturer_name` - Manufacturer (partial match)
- `device_name` - Device name (partial match)
- `report_number` - Specific report number
- `limit` - Max results (default: 100, max: 10000)
- `offset` - Pagination offset

**Examples:**

```bash
# Get all injury reports
curl "http://localhost:8000/api/v1/device-events?event_type=Injury&limit=10"

# Filter by date range
curl "http://localhost:8000/api/v1/device-events?date_received_start=20250801&date_received_end=20250831"

# Search by manufacturer
curl "http://localhost:8000/api/v1/device-events?manufacturer_name=Boston&limit=20"

# Pagination
curl "http://localhost:8000/api/v1/device-events?limit=100&offset=0"
```

Response:
```json
{
  "total": 3541,
  "page": 1,
  "page_size": 10,
  "results": [
    {
      "report_number": "9611993-2025-100681",
      "date_received": "20250704",
      "event_type": "Injury",
      "event_location": "",
      "manufacturer_name": "...",
      "device_name": "..."
    }
  ]
}
```

#### `GET /api/v1/device-events/stats`
Get aggregated statistics

```bash
curl http://localhost:8000/api/v1/device-events/stats
```

Response:
```json
{
  "total_reports": 5000,
  "event_types": {
    "Injury": 3541,
    "Malfunction": 1444,
    "Death": 13,
    "Other": 2
  },
  "top_manufacturers": [
    {"name": "Boston Scientific", "count": 245}
  ],
  "top_locations": [
    {"location": "Not Specified", "count": 3202},
    {"location": "OUTPATIENT TREATMENT FACILITY", "count": 912}
  ],
  "recent_reports": [
    {"date": "20250829", "count": 13}
  ],
  "date_range": {
    "min": "20250704",
    "max": "20250829"
  }
}
```

#### `GET /api/v1/device-events/export`
Export device events to CSV or JSON

**Parameters:**
- `format` - Export format: `csv` or `json`
- `event_type` - Filter by event type
- `date_received_start` - Start date
- `date_received_end` - End date
- `limit` - Max records (default: 10000, max: 100000)

```bash
# Download as CSV
curl "http://localhost:8000/api/v1/device-events/export?format=csv&event_type=Injury" > injuries.csv

# Download as JSON
curl "http://localhost:8000/api/v1/device-events/export?format=json&limit=1000" > events.json
```

---

### Analytics - FAERS Drug-Event Signal Detection

#### `GET /api/v1/analytics/total-reports`
Get total count of safety reports

```bash
curl http://localhost:8000/api/v1/analytics/total-reports
```

Response:
```json
{
  "total_safety_reports": 5000,
  "source": "device_events",
  "note": "FAERS tables not found. Showing device event count instead."
}
```

#### `GET /api/v1/analytics/drug-reports`
Get report count for a specific drug

**Parameters:**
- `medicinal_product` - Drug name (required)
- `case_sensitive` - Case-sensitive search (default: false)

```bash
# Case-insensitive search
curl "http://localhost:8000/api/v1/analytics/drug-reports?medicinal_product=aspirin"

# Case-sensitive
curl "http://localhost:8000/api/v1/analytics/drug-reports?medicinal_product=Aspirin&case_sensitive=true"
```

Response:
```json
{
  "medicinal_product": "aspirin",
  "total_reports": 1523,
  "unique_safety_reports": 1420
}
```

#### `GET /api/v1/analytics/signal-detection`
Detect adverse event signals for a drug

**Parameters:**
- `medicinal_product` - Drug name (required)
- `min_report_count` - Minimum report threshold (default: 3)
- `limit` - Max signals to return (default: 100)

```bash
curl "http://localhost:8000/api/v1/analytics/signal-detection?medicinal_product=aspirin&min_report_count=5&limit=20"
```

Response:
```json
{
  "medicinal_product": "aspirin",
  "total_reports": 1523,
  "unique_reactions": 15,
  "signals": [
    {
      "reaction_term": "Nausea",
      "report_count": 234,
      "percentage": 15.36
    },
    {
      "reaction_term": "Headache",
      "report_count": 189,
      "percentage": 12.41
    }
  ],
  "analysis_timestamp": "2025-11-22T14:30:00Z"
}
```

#### `GET /api/v1/analytics/drug-reactions`
Get detailed drug-reaction records

**Parameters:**
- `medicinal_product` - Drug name (required)
- `reaction_term` - Specific reaction filter (optional)
- `limit` - Max results (default: 100)

```bash
# All reactions for a drug
curl "http://localhost:8000/api/v1/analytics/drug-reactions?medicinal_product=aspirin&limit=50"

# Specific reaction
curl "http://localhost:8000/api/v1/analytics/drug-reactions?medicinal_product=aspirin&reaction_term=Nausea"
```

Response:
```json
{
  "total": 234,
  "medicinal_product": "aspirin",
  "reaction_term": "Nausea",
  "results": [
    {
      "safety_report_id": "12345678",
      "medicinal_product": "aspirin",
      "reaction_term": "Nausea",
      "outcome": "Recovered"
    }
  ]
}
```

#### `POST /api/v1/analytics/custom-query`
Execute custom SQL queries

**⚠️ Warning**: Only SELECT queries allowed. Restricted for security.

**Parameters:**
- `query` - SQL query (required)
- `limit` - Row limit (default: 1000)

```bash
curl -X POST "http://localhost:8000/api/v1/analytics/custom-query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "SELECT event_type, COUNT(*) as count FROM device_events GROUP BY event_type",
    "limit": 100
  }'
```

---

## Python Client Examples

### Using `requests`

```python
import requests

BASE_URL = "http://localhost:8000/api/v1"

# Get health status
response = requests.get(f"{BASE_URL}/health")
print(response.json())

# Query device events
params = {
    "event_type": "Injury",
    "limit": 10
}
response = requests.get(f"{BASE_URL}/device-events", params=params)
data = response.json()
print(f"Found {data['total']} injury reports")

# Get statistics
response = requests.get(f"{BASE_URL}/device-events/stats")
stats = response.json()
print(f"Total reports: {stats['total_reports']}")

# Signal detection (if FAERS loaded)
params = {
    "medicinal_product": "aspirin",
    "min_report_count": 5
}
response = requests.get(f"{BASE_URL}/analytics/signal-detection", params=params)
if response.status_code == 200:
    signals = response.json()
    print(f"Found {signals['unique_reactions']} signals for {signals['medicinal_product']}")
```

### Using `httpx` (async)

```python
import httpx
import asyncio

async def fetch_data():
    async with httpx.AsyncClient() as client:
        # Get device events
        response = await client.get(
            "http://localhost:8000/api/v1/device-events",
            params={"limit": 100}
        )
        data = response.json()
        print(f"Retrieved {len(data['results'])} events")

asyncio.run(fetch_data())
```

---

## Loading FAERS Data

The analytics endpoints require FAERS tables. To load FAERS data:

### 1. Download FAERS Data

Visit: https://fis.fda.gov/extensions/FPD-QDE-FAERS/FPD-QDE-FAERS.html

Download quarterly data files.

### 2. Process FAERS JSON Files

```bash
# Process drug table
uv run fda-engine process /path/to/faers/drug*.json --table-name drug

# Process reaction table
uv run fda-engine process /path/to/faers/reac*.json --table-name reaction

# Process case details
uv run fda-engine process /path/to/faers/demo*.json --table-name casedetails
```

### 3. Create DuckDB Tables

```bash
# Create tables from Parquet
uv run fda-engine create-tables --database fda.db

# Or manually
uv run fda-engine query "CREATE TABLE drug AS SELECT * FROM read_parquet('data/parquet/drug')" --database fda.db
uv run fda-engine query "CREATE TABLE reaction AS SELECT * FROM read_parquet('data/parquet/reaction')" --database fda.db
```

---

## Configuration

### Environment Variables

Create `.env.development`:

```bash
FDA_ENGINE_API__HOST=0.0.0.0
FDA_ENGINE_API__PORT=8000
FDA_ENGINE_API__RELOAD=true
FDA_ENGINE_API__WORKERS=1

# CORS settings
FDA_ENGINE_API__CORS_ORIGINS=["http://localhost:3000", "http://localhost:8080"]

# Database
FDA_ENGINE_DUCKDB__DATABASE_PATH=fda.db
FDA_ENGINE_DUCKDB__MEMORY_LIMIT=8GB
FDA_ENGINE_DUCKDB__THREADS=4
```

### YAML Configuration

Update `config/development.yaml`:

```yaml
api:
  host: "0.0.0.0"
  port: 8000
  reload: true
  workers: 1
  cors_origins:
    - "http://localhost:3000"

duckdb:
  database_path: "fda.db"
  memory_limit: "8GB"
  threads: 4
```

---

## Docker Deployment

### Build and Run

```bash
# Build image
docker build -t fda-api .

# Run container
docker run -d \
  --name fda-api \
  -p 8000:8000 \
  -v $(pwd)/fda.db:/app/fda.db \
  -v $(pwd)/data:/app/data \
  fda-api

# Check logs
docker logs -f fda-api
```

### Docker Compose

```yaml
# docker-compose.yml
version: '3.8'

services:
  api:
    build: .
    command: uvicorn api_server:app --host 0.0.0.0 --port 8000
    ports:
      - "8000:8000"
    volumes:
      - ./fda.db:/app/fda.db
      - ./data:/app/data
    environment:
      - FDA_ENGINE_ENV=production
```

Run:
```bash
docker-compose up -d
```

---

## Testing

### Manual Testing

```bash
# Health check
curl http://localhost:8000/api/v1/health

# Get stats
curl http://localhost:8000/api/v1/device-events/stats | jq

# Query with filters
curl "http://localhost:8000/api/v1/device-events?event_type=Injury&limit=5" | jq
```

### Automated Tests

Create `tests/test_api.py`:

```python
from fastapi.testclient import TestClient
from fda_engine.api import app

client = TestClient(app)

def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert "status" in response.json()

def test_device_events():
    response = client.get("/api/v1/device-events?limit=10")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "results" in data
```

Run tests:
```bash
uv run pytest tests/test_api.py -v
```

---

## Production Deployment

### Performance Tips

1. **Use multiple workers**:
   ```bash
   uvicorn api_server:app --workers 4 --host 0.0.0.0 --port 8000
   ```

2. **Enable database connection pooling**:
   Configure DuckDB with appropriate memory limits

3. **Add caching**:
   Use Redis for frequently accessed queries

4. **Load balancing**:
   Deploy behind nginx or HAProxy

### Security

1. **Disable custom query endpoint** in production
2. **Add authentication** (JWT, OAuth2)
3. **Rate limiting** (e.g., using slowapi)
4. **CORS configuration** - restrict origins
5. **HTTPS only** - use certificates

### Monitoring

Access Prometheus metrics:
```bash
curl http://localhost:8000/metrics
```

---

## Troubleshooting

### Database not available

```json
{"detail": "Database not available"}
```

**Solution**: Ensure `fda.db` exists in the project root:
```bash
uv run fda-engine create-tables --database fda.db
```

### FAERS tables not found

```json
{"detail": "FAERS 'drug' table not found"}
```

**Solution**: Load FAERS data first (see "Loading FAERS Data" section)

### Port already in use

```bash
ERROR: Address already in use
```

**Solution**: Use a different port:
```bash
uv run uvicorn api_server:app --port 8001
```

---

## API Reference Summary

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/health` | GET | Health check |
| `/api/v1/tables` | GET | List database tables |
| `/api/v1/device-events` | GET | Query device events |
| `/api/v1/device-events/stats` | GET | Event statistics |
| `/api/v1/device-events/export` | GET | Export events |
| `/api/v1/analytics/total-reports` | GET | Total safety reports |
| `/api/v1/analytics/drug-reports` | GET | Drug report count |
| `/api/v1/analytics/signal-detection` | GET | Drug signal detection |
| `/api/v1/analytics/drug-reactions` | GET | Drug-reaction details |
| `/api/v1/analytics/custom-query` | POST | Custom SQL query |

---

## Next Steps

1. ✅ Start the API server
2. ✅ Test endpoints using Swagger UI
3. ✅ Load FAERS data for analytics
4. ✅ Build frontend dashboard
5. ✅ Deploy to production

**🎉 Your FDA API is ready!**
