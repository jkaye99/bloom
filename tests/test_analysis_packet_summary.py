from bloom.analysis.packet_summary import build_packet_summary
from bloom.models import AnalysisHealth, FileImpact


def test_build_packet_summary_emits_soft_note_for_single_unavailable_changed_file() -> None:
    impacts = [
        FileImpact(
            path="src/app.py",
            change_origin="committed",
            analysis_mode="unavailable",
            file_role="general_source",
            review_focus_score=1,
            risk_score=1,
        )
    ]
    analysis_health = AnalysisHealth(
        changed_file_count=1,
        unavailable_changed_file_count=1,
        unavailable_count=1,
        inline_comment_safe=True,
        summary_warning=None,
    )

    summary, _, _ = build_packet_summary(
        impacts,
        [],
        review_mode="branch",
        packet_profile="standard",
        analysis_health=analysis_health,
    )

    assert "Analysis note: 1 changed file had unavailable analysis." in summary
