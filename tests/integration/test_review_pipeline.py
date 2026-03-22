from __future__ import annotations

from bloom.models import (
    ChangedFile,
    FileImpact,
    ReviewPacket,
)
from bloom.providers.base import ReviewerProvider
from bloom.review import run_review_pipeline


class FakeProvider(ReviewerProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self._responses: list[dict] = [
            {
                "summary": "Scout summary",
                "priority_files": [
                    {
                        "path": "bloom/app.py",
                        "change_origin": "committed",
                        "reason": "Provider factory wiring is important",
                    }
                ],
            },
            {
                "summary": "Scholar summary",
                "notes": [
                    {
                        "file": "bloom/app.py",
                        "change_origin": "committed",
                        "observations": [
                            "Factory selection adds a configuration boundary."
                        ],
                        "observed_risks": [
                            "Bad provider keys now fail at runtime."
                        ],
                        "suggested_followups": [
                            "Validate provider names clearly at the CLI boundary."
                        ],
                    }
                ],
            },
            {
                "summary": "Final review summary",
                "overall_risk": "medium",
                "findings": [
                    {
                        "category": "architecture",
                        "severity": "medium",
                        "file": "bloom/app.py",
                        "title": "Factory-based provider instantiation risks",
                        "evidence": "run_review_job now uses a provider string parameter to instantiate objects via a factory.",
                        "explanation": "Moving from concrete class injection to string-based factory resolution introduces runtime failure paths if providers are invalid or misconfigured.",
                        "suggestion": "Validate provider keys and provider-specific setup early.",
                        "confidence": "medium",
                    }
                ],
                "missing_tests": [],
                "architectural_notes": [],
            },
        ]

    @property
    def provider_name(self) -> str:
        return "fake"

    @property
    def model_name(self) -> str:
        return "fake-model"

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        raise NotImplementedError("This test only exercises generate_json().")

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict:
        self.calls.append((system_prompt, user_prompt))
        return self._responses.pop(0)


def test_run_review_pipeline_orchestrates_three_stage_review(monkeypatch) -> None:
    import bloom.review as review_module

    provider = FakeProvider()

    packet = ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        architectural_memory={"runs": 2},
        changed_files=[
            ChangedFile(
                path="bloom/app.py",
                status="M",
                patch="@@ -1,1 +1,1 @@",
                change_origin="committed",
            ),
            ChangedFile(
                path="bloom/providers/factory.py",
                status="M",
                patch="@@ -1,1 +1,1 @@",
                change_origin="committed",
            ),
        ],
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                review_focus_score=8,
                risk_score=6,
            ),
            FileImpact(
                path="bloom/providers/factory.py",
                change_origin="committed",
                review_focus_score=4,
                risk_score=3,
            ),
        ],
        neighbors=[],
        summary="Packet summary",
    )

    captured: dict[str, object] = {}

    def fake_build_scout_prompt(packet_obj: ReviewPacket) -> str:
        captured["scout_packet"] = packet_obj
        return "SCOUT USER PROMPT"

    def fake_build_scholar_prompt(
        packet_obj: ReviewPacket,
        priorities: list[tuple[str, str]],
    ) -> str:
        captured["scholar_packet"] = packet_obj
        captured["scholar_priorities"] = priorities
        return "SCHOLAR USER PROMPT"

    def fake_build_scribe_prompt(
        packet_obj: ReviewPacket,
        priorities: list[tuple[str, str]],
        scout_dict: dict,
        scholar_dict: dict,
    ) -> str:
        captured["scribe_packet"] = packet_obj
        captured["scribe_priorities"] = priorities
        captured["scribe_scout"] = scout_dict
        captured["scribe_scholar"] = scholar_dict
        return "SCRIBE USER PROMPT"

    monkeypatch.setattr(review_module, "build_scout_prompt", fake_build_scout_prompt)
    monkeypatch.setattr(review_module, "build_scholar_prompt", fake_build_scholar_prompt)
    monkeypatch.setattr(review_module, "build_scribe_prompt", fake_build_scribe_prompt)

    final_result, scout_result, scholar_result = run_review_pipeline(provider, packet)

    assert len(provider.calls) == 3

    assert provider.calls[0][0] == review_module.SCOUT_SYSTEM_PROMPT
    assert provider.calls[0][1] == "SCOUT USER PROMPT"

    assert provider.calls[1][0] == review_module.SCHOLAR_SYSTEM_PROMPT
    assert provider.calls[1][1] == "SCHOLAR USER PROMPT"

    assert provider.calls[2][0] == review_module.SCRIBE_SYSTEM_PROMPT
    assert provider.calls[2][1] == "SCRIBE USER PROMPT"

    assert captured["scout_packet"] is packet
    assert captured["scholar_packet"] is packet
    assert captured["scribe_packet"] is packet

    assert captured["scholar_priorities"] == [("bloom/app.py", "committed")]
    assert captured["scribe_priorities"] == [("bloom/app.py", "committed")]

    assert captured["scribe_scout"] == scout_result.to_dict()
    assert captured["scribe_scholar"] == scholar_result.to_dict()

    assert final_result.summary == "Final review summary"
    assert final_result.overall_risk == "medium"
    assert len(final_result.findings) == 1
    assert final_result.findings[0].title == "Factory-based provider instantiation risks"

    assert scout_result.summary == "Scout summary"
    assert len(scout_result.priority_files) == 1
    assert scout_result.priority_files[0].path == "bloom/app.py"

    assert scholar_result.summary == "Scholar summary"
    assert len(scholar_result.notes) == 1
    assert scholar_result.notes[0].file == "bloom/app.py"
