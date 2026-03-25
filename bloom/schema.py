from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class BloomModel(BaseModel):
    """Base model for immutable Bloom boundary contracts.

    Bloom uses immutability as the default model behavior. Mutable models
    should be opt-in and explicit.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


class StrictBloomModel(BaseModel):
    """Base model for immutable, strict Bloom boundary contracts."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
    )


class BloomMutableModel(BaseModel):
    """Base model for mutable Bloom boundary contracts."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
    )


class StrictBloomMutableModel(BaseModel):
    """Base model for mutable, strict Bloom boundary contracts."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        strict=True,
    )
