"""Test fixtures and sample data."""

import json
from pathlib import Path

# Sample FDA adverse event data (simplified structure)
SAMPLE_ADVERSE_EVENT = {
    "safetyreportid": "12345678",
    "receivedate": "20240115",
    "serious": "1",
    "patient": {
        "patientonsetage": "45",
        "patientsex": "1",
        "patientweight": "75",
        "reaction": [
            {"reactionmeddrapt": "Headache", "reactionoutcome": "1"},
            {"reactionmeddrapt": "Nausea", "reactionoutcome": "2"},
        ],
    },
    "drug": [
        {
            "medicinalproduct": "ASPIRIN",
            "drugcharacterization": "1",
            "drugdosagetext": "100mg daily",
        },
        {
            "medicinalproduct": "IBUPROFEN",
            "drugcharacterization": "2",
            "drugdosagetext": "200mg as needed",
        },
    ],
}


def create_sample_json_file(output_path: Path, num_records: int = 10) -> None:
    """
    Create a sample JSON file with FDA adverse event data.

    Args:
        output_path: Path to output file
        num_records: Number of records to generate
    """
    records = []

    for i in range(num_records):
        record = SAMPLE_ADVERSE_EVENT.copy()
        record["safetyreportid"] = f"{12345678 + i}"
        records.append(record)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        json.dump({"results": records}, f, indent=2)


if __name__ == "__main__":
    # Generate sample data
    create_sample_json_file(Path("tests/fixtures/sample_adverse_events.json"), num_records=100)
    print("Created sample data file")
