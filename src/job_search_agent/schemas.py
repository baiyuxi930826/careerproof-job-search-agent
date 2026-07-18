from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .paths import SCHEMAS_DIR


class SchemaValidationError(ValueError):
    pass


def load_schema(name: str) -> dict[str, Any]:
    path = SCHEMAS_DIR / name
    if not path.exists() and not name.endswith(".json"):
        path = SCHEMAS_DIR / f"{name}.schema.json"
    if not path.exists():
        raise FileNotFoundError(f"Schema not found: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_json(data: Any, schema_name: str) -> None:
    schema = load_schema(schema_name)
    _validate_basic(data, schema, "$")


def _validate_basic(data: Any, schema: dict[str, Any], path: str) -> None:
    expected = schema.get("type")
    if expected:
        allowed = expected if isinstance(expected, list) else [expected]
        if not any(_matches_type(data, item) for item in allowed):
            raise SchemaValidationError(f"{path}: expected {expected}, got {type(data).__name__}")

    if "enum" in schema and data not in schema["enum"]:
        raise SchemaValidationError(f"{path}: {data!r} not in enum {schema['enum']!r}")

    if isinstance(data, dict):
        for key in schema.get("required", []):
            if key not in data:
                raise SchemaValidationError(f"{path}: missing required key {key!r}")
        properties = schema.get("properties", {})
        for key, value in data.items():
            if key in properties:
                _validate_basic(value, properties[key], f"{path}.{key}")

    if isinstance(data, list):
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, value in enumerate(data):
                _validate_basic(value, item_schema, f"{path}[{index}]")


def _matches_type(data: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(data, dict)
    if expected == "array":
        return isinstance(data, list)
    if expected == "string":
        return isinstance(data, str)
    if expected == "number":
        return isinstance(data, (int, float)) and not isinstance(data, bool)
    if expected == "integer":
        return isinstance(data, int) and not isinstance(data, bool)
    if expected == "boolean":
        return isinstance(data, bool)
    if expected == "null":
        return data is None
    return True
