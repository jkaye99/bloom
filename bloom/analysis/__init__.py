from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .packet_builder import build_review_packet

__all__ = ["build_review_packet"]


def __getattr__(name: str):
    if name == "build_review_packet":
        from .packet_builder import build_review_packet
        return build_review_packet
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
