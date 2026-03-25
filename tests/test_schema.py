from __future__ import annotations

import pytest
from pydantic import ValidationError

from bloom.schema import (
    BloomModel,
    BloomMutableModel,
    StrictBloomModel,
    StrictBloomMutableModel,
)


class ExampleModel(BloomModel):
    name: str


class ExampleMutableModel(BloomMutableModel):
    name: str
    count: int


class ExampleStrictModel(StrictBloomModel):
    count: int


class ExampleStrictMutableModel(StrictBloomMutableModel):
    count: int


def test_bloom_model_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ExampleModel(name="demo", extra_field=True)


def test_bloom_model_is_immutable() -> None:
    model = ExampleModel(name="demo")

    with pytest.raises(ValidationError):
        model.name = "updated"


def test_bloom_mutable_model_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ExampleMutableModel(name="demo", count=1, extra_field=True)


def test_bloom_mutable_model_validates_assignment() -> None:
    model = ExampleMutableModel(name="demo", count=1)

    with pytest.raises(ValidationError):
        model.count = "not-an-int"


def test_strict_bloom_model_rejects_hidden_type_coercion() -> None:
    with pytest.raises(ValidationError):
        ExampleStrictModel(count="2")


def test_strict_bloom_mutable_model_rejects_hidden_assignment_coercion() -> None:
    model = ExampleStrictMutableModel(count=1)

    with pytest.raises(ValidationError):
        model.count = "2"


def test_model_json_schema_remains_available_directly_from_models() -> None:
    schema = ExampleMutableModel.model_json_schema()

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["name", "count"]
    assert schema["properties"]["name"]["type"] == "string"
    assert schema["properties"]["count"]["type"] == "integer"
