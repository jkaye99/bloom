from __future__ import annotations

import sys
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Literal, TextIO

StageName = Literal["scout", "scholar", "scribe"]
ProgressKind = Literal["start", "finish"]

_STAGE_ORDER: tuple[StageName, ...] = ("scout", "scholar", "scribe")
_STAGE_NUMBERS: dict[StageName, int] = {
    stage: index for index, stage in enumerate(_STAGE_ORDER, start=1)
}


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    kind: ProgressKind
    stage: StageName
    message: str
    elapsed_seconds: float | None = None


class ProgressReporter(AbstractContextManager["ProgressReporter"]):
    def __init__(
        self,
        *,
        quiet: bool = False,
        stream: TextIO | None = None,
        is_tty: bool | None = None,
    ) -> None:
        self.enabled = not quiet
        self._stream = stream or sys.stderr
        if is_tty is None:
            self._is_tty = bool(getattr(self._stream, "isatty", lambda: False)())
        else:
            self._is_tty = is_tty
        self._last_messages: dict[StageName, str] = {}

    def __enter__(self) -> "ProgressReporter":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def emit(self, event: ProgressEvent) -> None:
        if not self.enabled:
            return

        if event.kind == "start":
            self._last_messages[event.stage] = event.message
            self._write(f"{self._prefix(event.stage)} {event.message}...\n")
            return

        message = event.message or self._last_messages.get(event.stage, "Working")
        elapsed = ""
        if event.elapsed_seconds is not None:
            elapsed = f" ({event.elapsed_seconds:.1f}s)"
        self._write(f"{self._prefix(event.stage)} {message}...{elapsed}\n")

    def _prefix(self, stage: StageName) -> str:
        number = _STAGE_NUMBERS[stage]
        return f"[{number}/{len(_STAGE_ORDER)}]"

    def _write(self, text: str) -> None:
        # For now, tty and non-tty both emit line-based progress. That keeps
        # captured CI logs readable and avoids relying on terminal cursor control.
        self._stream.write(text)
        self._stream.flush()


def build_progress_reporter(
    *,
    quiet: bool = False,
    stream: TextIO | None = None,
    is_tty: bool | None = None,
) -> ProgressReporter:
    return ProgressReporter(quiet=quiet, stream=stream, is_tty=is_tty)
