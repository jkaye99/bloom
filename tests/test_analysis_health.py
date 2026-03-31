from bloom.analysis.analysis_health import build_analysis_health
from bloom.analysis.models import ImpactAssessment


def _impact(path: str, *, analysis_mode: str, review_focus_score: int = 0, risk_score: int = 0) -> ImpactAssessment:
    return ImpactAssessment(
        path=path,
        change_origin="committed",
        analysis_mode=analysis_mode,
        review_focus_score=review_focus_score,
        risk_score=risk_score,
        analysis_issues=[],
    )


def test_single_unavailable_changed_file_is_not_inline_unsafe() -> None:
    health = build_analysis_health(
        [_impact("src/app.py", analysis_mode="unavailable", review_focus_score=1, risk_score=1)],
        [],
    )

    assert health.unavailable_changed_file_count == 1
    assert health.summary_warning is None
    assert health.inline_comment_safe is True


def test_two_unavailable_changed_files_emit_warning_and_disable_inline_comments() -> None:
    health = build_analysis_health(
        [
            _impact("src/a.py", analysis_mode="unavailable"),
            _impact("src/b.py", analysis_mode="unavailable"),
        ],
        [],
    )

    assert health.unavailable_changed_file_count == 2
    assert health.summary_warning is not None
    assert "2 changed file(s) had unavailable analysis" in health.summary_warning
    assert health.inline_comment_safe is False
