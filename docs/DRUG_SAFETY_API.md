# Drug Safety API Endpoints (FAERS)

This document describes the FAERS (FDA Adverse Event Reporting System) drug safety API endpoints.

## Overview

These endpoints query the FAERS database for drug safety signal detection and analysis. The FAERS database contains adverse event reports for drugs and therapeutic biological products.

## Prerequisites

Before using these endpoints, you must load FAERS data into the database:

```bash
# Load FAERS data (example)
uv run fda-engine --env production load-faers --input-dir data/faers/
```

## API Endpoints

### 1. Get Total Safety Reports

**Endpoint:** `GET /api/v1/drug-safety/total-reports`

**Description:** Returns the total count of unique safety reports in the FAERS database.

**SQL Query:**
```sql
SELECT COUNT(DISTINCT safetyreportid) FROM jsuitefaers.casedetails1;
```

**Example Request:**
```bash
curl http://localhost:8000/api/v1/drug-safety/total-reports
```

**Example Response:**
```json
{
  "total_reports": 15000000,
  "database": "FAERS",
  "table": "jsuitefaers.casedetails1"
}
```

**Response Fields:**
- `total_reports` (integer): Total number of unique safety reports
- `database` (string): Database name (FAERS)
- `table` (string): Source table name

---

### 2. Get Reports by Drug Name

**Endpoint:** `GET /api/v1/drug-safety/reports-by-drug`

**Description:** Returns the count of safety reports for a specific drug/medicinal product.

**SQL Query:**
```sql
SELECT COUNT(DISTINCT d.safetyreportid)
FROM jsuitefaers.drug d
WHERE LOWER(d.medicinalproduct) = LOWER(?);
```

**Query Parameters:**
- `drug_name` (string, required): Name of the medicinal product (case-insensitive)

**Example Requests:**
```bash
# Query for aspirin reports
curl "http://localhost:8000/api/v1/drug-safety/reports-by-drug?drug_name=aspirin"

# Query for ibuprofen reports
curl "http://localhost:8000/api/v1/drug-safety/reports-by-drug?drug_name=IBUPROFEN"
```

**Example Response:**
```json
{
  "drug_name": "aspirin",
  "report_count": 45678,
  "database": "FAERS",
  "table": "jsuitefaers.drug",
  "note": "Count represents unique safety reports mentioning this drug"
}
```

**Response Fields:**
- `drug_name` (string): The queried drug name
- `report_count` (integer): Number of unique safety reports mentioning this drug
- `database` (string): Database name (FAERS)
- `table` (string): Source table name
- `note` (string): Explanation of the count

---

## Error Responses

### Database Not Loaded
**Status Code:** 404

```json
{
  "detail": "FAERS database not loaded. Please load FAERS data first."
}
```

### Invalid Drug Name
**Status Code:** 400

```json
{
  "detail": "Drug name cannot be empty"
}
```

### Database Error
**Status Code:** 500

```json
{
  "detail": "Error querying FAERS drug database: [error message]"
}
```

---

## Python Client Example

```python
import requests

# Base URL
base_url = "http://localhost:8000/api/v1"

# 1. Get total reports
response = requests.get(f"{base_url}/drug-safety/total-reports")
data = response.json()
print(f"Total FAERS reports: {data['total_reports']:,}")

# 2. Get reports for specific drug
drug_name = "aspirin"
response = requests.get(
    f"{base_url}/drug-safety/reports-by-drug",
    params={"drug_name": drug_name}
)
data = response.json()
print(f"Reports for {drug_name}: {data['report_count']:,}")
```

---

## cURL Examples

```bash
# 1. Get total safety reports
curl -X GET "http://localhost:8000/api/v1/drug-safety/total-reports" | jq

# 2. Query specific drug (with URL encoding for spaces)
curl -X GET "http://localhost:8000/api/v1/drug-safety/reports-by-drug?drug_name=acetaminophen" | jq

# 3. Multiple drug queries
for drug in "aspirin" "ibuprofen" "acetaminophen"; do
  echo "Drug: $drug"
  curl -s "http://localhost:8000/api/v1/drug-safety/reports-by-drug?drug_name=$drug" | jq '.report_count'
done
```

---

## Database Schema Requirements

The API expects the following FAERS database schema:

### Table: `jsuitefaers.casedetails1`
- `safetyreportid`: Unique identifier for each safety report

### Table: `jsuitefaers.drug`
- `safetyreportid`: Foreign key to casedetails1
- `medicinalproduct`: Name of the drug/medicinal product

---

## Notes

1. **Case-Insensitive Matching**: Drug name queries are case-insensitive
2. **Exact Match**: The drug name query performs exact matching (not partial)
3. **Distinct Counts**: All counts use `DISTINCT` to avoid duplicate reports
4. **Performance**: Queries are optimized for large datasets using DuckDB

---

## API Documentation

For interactive API documentation, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

---

## Related Documentation

- [API Guide](API_GUIDE.md)
- [Configuration](CONFIGURATION.md)
- [Workflow Guide](../WORKFLOW_GUIDE.md)
