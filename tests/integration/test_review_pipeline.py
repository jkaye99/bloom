from __future__ import annotations

import pytest

from bloom.models import (
    ChangedFile,
    FileImpact,
    ReviewPacket,
)
from bloom.providers.base import ReviewerProvider
from bloom.providers.errors import ProviderResponseError
from bloom.review import run_review_pipeline


class FakeProvider(ReviewerProvider):
    def __init__(self, responses: list[dict]) -> None:
        self.calls: list[tuple[str, str]] = []
        self._responses = list(responses)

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


_SCOUT_RESPONSE = {
    "summary": "Scout summary",
    "priority_files": [
        {
            "path": "bloom/app.py",
            "change_origin": "committed",
            "reason": "Provider factory wiring is important",
        }
    ],
}

_SCHOLAR_RESPONSE = {
    "summary": "Scholar summary",
    "notes": [
        {
            "file": "bloom/app.py",
            "change_origin": "committed",
            "observations": ["Factory selection adds a configuration boundary."],
            "observed_risks": ["Bad provider keys now fail at runtime."],
            "suggested_followups": ["Validate provider names clearly at the CLI boundary."],
        }
    ],
}

_SCRIBE_RESPONSE = {
    "summary": "Final review summary",
    "overall_risk": "medium",
    "findings": [
        {
            "category": "architecture",
            "severity": "medium",
            "file": "bloom/app.py",
            "change_origin": "committed",
            "title": "Factory-based provider instantiation risks",
            "evidence": "run_review_job now uses a provider string parameter to instantiate objects via a factory.",
            "explanation": "Moving from concrete class injection to string-based factory resolution introduces runtime failure paths if providers are invalid or misconfigured.",
            "suggestion": "Validate provider keys and provider-specific setup early.",
            "confidence": "medium",
        }
    ],
    "missing_tests": [],
    "architectural_notes": [],
}


def make_packet() -> ReviewPacket:
    return ReviewPacket(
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


def test_run_review_pipeline_orchestrates_three_stage_review(monkeypatch) -> None:
    import bloom.review as review_module

    scout_provider = FakeProvider([_SCOUT_RESPONSE])
    scholar_provider = FakeProvider([_SCHOLAR_RESPONSE])
    scribe_provider = FakeProvider([_SCRIBE_RESPONSE])

    packet = make_packet()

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
        scout_model,
        scholar_model,
    ) -> str:
        captured["scribe_packet"] = packet_obj
        captured["scribe_priorities"] = priorities
        captured["scribe_scout"] = scout_model
        captured["scribe_scholar"] = scholar_model
        return "SCRIBE USER PROMPT"

    monkeypatch.setattr(review_module, "build_scout_prompt", fake_build_scout_prompt)
    monkeypatch.setattr(review_module, "build_scholar_prompt", fake_build_scholar_prompt)
    monkeypatch.setattr(review_module, "build_scribe_prompt", fake_build_scribe_prompt)

    final_result, scout_result, scholar_result, stage_timings = run_review_pipeline(
        scout_provider=scout_provider,
        scholar_provider=scholar_provider,
        scribe_provider=scribe_provider,
        packet=packet,
    )

    assert len(scout_provider.calls) == 1
    assert len(scholar_provider.calls) == 1
    assert len(scribe_provider.calls) == 1

    assert scout_provider.calls[0][0] == review_module.SCOUT_SYSTEM_PROMPT
    assert scout_provider.calls[0][1] == "SCOUT USER PROMPT"

    assert scholar_provider.calls[0][0] == review_module.SCHOLAR_SYSTEM_PROMPT
    assert scholar_provider.calls[0][1] == "SCHOLAR USER PROMPT"

    assert scribe_provider.calls[0][0] == review_module.SCRIBE_SYSTEM_PROMPT
    assert scribe_provider.calls[0][1] == "SCRIBE USER PROMPT"

    assert captured["scout_packet"] is packet
    assert captured["scholar_packet"] is packet
    assert captured["scribe_packet"] is packet

    assert captured["scholar_priorities"] == [("bloom/app.py", "committed")]
    assert captured["scribe_priorities"] == [("bloom/app.py", "committed")]

    assert captured["scribe_scout"] == scout_result
    assert captured["scribe_scholar"] == scholar_result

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


def test_run_review_pipeline_raises_clear_error_for_invalid_scout_payload() -> None:
    scout_provider = FakeProvider(
        [
            {
                "summary": "Scout summary",
                "priority_files": [
                    {
                        "path": "bloom/app.py",
                        "change_origin": "not-valid",
                        "reason": "bad enum",
                    }
                ],
            }
        ]
    )
    scholar_provider = FakeProvider([])
    scribe_provider = FakeProvider([])

    with pytest.raises(ProviderResponseError) as exc_info:
        run_review_pipeline(
            scout_provider=scout_provider,
            scholar_provider=scholar_provider,
            scribe_provider=scribe_provider,
            packet=make_packet(),
        )

    message = str(exc_info.value)
    assert "Scout response did not match expected schema." in message
    assert "priority_files.0.change_origin" in message


def test_run_review_pipeline_raises_clear_error_for_invalid_scribe_payload() -> None:
    scout_provider = FakeProvider([_SCOUT_RESPONSE])
    scholar_provider = FakeProvider([_SCHOLAR_RESPONSE])
    scribe_provider = FakeProvider(
        [
            {
                "summary": "Final review summary",
                "overall_risk": "not-valid",
                "findings": [],
                "missing_tests": [],
                "architectural_notes": [],
            }
        ]
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        run_review_pipeline(
            scout_provider=scout_provider,
            scholar_provider=scholar_provider,
            scribe_provider=scribe_provider,
            packet=make_packet(),
        )

    message = str(exc_info.value)
    assert "Scribe response did not match expected schema." in message
    assert "overall_risk" in message



def test_run_review_pipeline_rewrites_missing_tests_from_packet_evidence() -> None:
    packet = ReviewPacket(
        repo_root="/tmp/repo",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        triage_mode="standard",
        architectural_memory={"runs": 1},
        changed_files=[],
        impacts=[
            FileImpact(
                path="bloom/providers/factory.py",
                change_origin="committed",
                file_role="provider_behavior",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["Changed file sits on a behavior-bearing runtime boundary."],
                review_focus_score=8,
                risk_score=6,
            ),
            FileImpact(
                path="bloom/settings.py",
                change_origin="committed",
                file_role="settings_configuration",
                change_kind="behavior_update",
                is_behavioral=True,
                related_changed_tests=["tests/test_settings.py"],
                behavior_reasons=["Changed file sits on a behavior-bearing runtime boundary."],
                review_focus_score=7,
                risk_score=5,
            ),
        ],
        neighbors=[],
        summary="packet",
    )

    scout_provider = FakeProvider([
        {
            "priority_files": [
                {
                    "path": "bloom/providers/factory.py",
                    "change_origin": "committed",
                    "reason": "behavior",
                }
            ],
            "summary": "scout",
        }
    ])
    scholar_provider = FakeProvider([{"notes": [], "summary": "scholar"}])
    scribe_provider = FakeProvider([
        {
            "summary": "final",
            "overall_risk": "medium",
            "findings": [],
            "missing_tests": [
                {"file": "bloom/settings.py", "change_origin": "committed", "reason": "maybe missing tests"}
            ],
            "architectural_notes": [],
        }
    ])

    final_result, _scout_result, _scholar_result, stage_timings = run_review_pipeline(
        scout_provider=scout_provider,
        scholar_provider=scholar_provider,
        scribe_provider=scribe_provider,
        packet=packet,
    )

    assert [item.file for item in final_result.missing_tests] == ["bloom/providers/factory.py"]
    assert "no related changed tests linked" in final_result.missing_tests[0].reason
