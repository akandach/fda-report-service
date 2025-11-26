"""Tests for JSON flattener."""

import pytest

from fda_engine.transformation.flattener import JSONFlattener, normalize_field_names


class TestJSONFlattener:
    """Test JSON flattening functionality."""

    def test_simple_flatten(self):
        """Test flattening of simple nested object."""
        flattener = JSONFlattener(array_handling="skip")

        data = {
            "patient": {"age": 45, "gender": "M"},
            "drug": {"name": "DrugX", "dose": "10mg"},
        }

        result = flattener.flatten(data)

        assert result["patient.age"] == 45
        assert result["patient.gender"] == "M"
        assert result["drug.name"] == "DrugX"
        assert result["drug.dose"] == "10mg"

    def test_array_explode(self):
        """Test array explosion into multiple rows."""
        flattener = JSONFlattener(array_handling="explode")

        data = {
            "patient": {"age": 45},
            "reactions": [{"term": "headache"}, {"term": "nausea"}],
        }

        result = flattener.flatten(data)

        assert isinstance(result, list)
        assert len(result) == 2
        assert result[0]["patient.age"] == 45
        assert result[0]["reactions.term"] == "headache"
        assert result[1]["reactions.term"] == "nausea"

    def test_array_json_string(self):
        """Test array conversion to JSON string."""
        flattener = JSONFlattener(array_handling="json_string")

        data = {"items": [1, 2, 3]}

        result = flattener.flatten(data)

        assert "items" in result
        assert "[1, 2, 3]" in result["items"]

    def test_max_depth(self):
        """Test maximum depth limitation."""
        flattener = JSONFlattener(max_depth=2, array_handling="skip")

        data = {"level1": {"level2": {"level3": {"level4": "value"}}}}

        result = flattener.flatten(data)

        # Should stop at level 2
        assert "level1.level2" in result

    def test_normalize_field_names(self):
        """Test field name normalization."""
        data = {
            "Patient Name": "John",
            "drug-name": "DrugX",
            "test.field": "value",
            "123field": "num",
        }

        normalized = normalize_field_names(data)

        assert "patient_name" in normalized
        assert "drug_name" in normalized
        assert "test_field" in normalized
        assert "col_123field" in normalized


class TestBatchFlattening:
    """Test batch flattening operations."""

    def test_flatten_batch(self):
        """Test flattening multiple records."""
        flattener = JSONFlattener(array_handling="skip")

        records = [
            {"patient": {"age": 45}},
            {"patient": {"age": 50}},
            {"patient": {"age": 35}},
        ]

        result = flattener.flatten_batch(records)

        assert len(result) == 3
        assert all("patient.age" in r for r in result)

    def test_flatten_batch_with_explosion(self):
        """Test batch flattening with array explosion."""
        flattener = JSONFlattener(array_handling="explode")

        records = [
            {"items": [{"id": 1}, {"id": 2}]},
            {"items": [{"id": 3}]},
        ]

        result = flattener.flatten_batch(records)

        # First record explodes to 2, second to 1 = 3 total
        assert len(result) >= 3
