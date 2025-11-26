"""Ingestion package."""

from fda_engine.ingestion.json_reader import JSONReader, MultiFileReader, SchemaInferrer

__all__ = ["JSONReader", "MultiFileReader", "SchemaInferrer"]
