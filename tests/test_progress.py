from __future__ import annotations

from io import StringIO

from bloom.progress import ProgressEvent, build_progress_reporter


def test_progress_reporter_emits_numbered_start_and_finish_lines() -> None:
    stream = StringIO()

    with build_progress_reporter(stream=stream, is_tty=False) as reporter:
        reporter.emit(
            ProgressEvent(
                kind="start",
                stage="scout",
                message="Scouting priority files",
            )
        )
        reporter.emit(
            ProgressEvent(
                kind="finish",
                stage="scout",
                message="Scouting priority files",
                elapsed_seconds=0.8,
            )
        )

    assert stream.getvalue() == (
        "[1/3] Scouting priority files...\n"
        "[1/3] Scouting priority files... (0.8s)\n"
    )


def test_progress_reporter_quiet_mode_suppresses_output() -> None:
    stream = StringIO()

    with build_progress_reporter(quiet=True, stream=stream, is_tty=False) as reporter:
        reporter.emit(
            ProgressEvent(
                kind="start",
                stage="scribe",
                message="Writing review",
            )
        )

    assert stream.getvalue() == ""
