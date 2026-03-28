from __future__ import annotations

from bloom.models import ChangedFile, FileImpact, ReviewPacket
from bloom.providers.base import ReviewerProvider
from bloom.review import run_review_pipeline


class FakeProvider(ReviewerProvider):
    def __init__(self, responses: list[dict]) -> None:
        self._responses = list(responses)

    @property
    def provider_name(self) -> str:
        return 'fake'

    @property
    def model_name(self) -> str:
        return 'fake-model'

    def generate_text(self, *, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError

    def generate_json(self, *, system_prompt: str, user_prompt: str) -> dict:
        return self._responses.pop(0)


def _packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root='.',
        base_ref='main',
        merge_base='abc123',
        review_mode='branch',
        architectural_memory={'runs': 1},
        changed_files=[
            ChangedFile(
                path='bloom/settings.py',
                status='M',
                patch='@@ patch',
                change_origin='committed',
            )
        ],
        impacts=[
            FileImpact(
                path='bloom/settings.py',
                change_origin='committed',
                file_role='settings_configuration',
                change_kind='schema_only',
                is_behavioral=False,
                review_focus_score=5,
                risk_score=4,
            )
        ],
        neighbors=[],
        summary='Packet summary',
    )


def test_run_review_pipeline_demotes_generic_migration_finding_to_architectural_note() -> None:
    scout_provider = FakeProvider(
        [
            {
                'summary': 'Scout summary',
                'priority_files': [
                    {
                        'path': 'bloom/settings.py',
                        'change_origin': 'committed',
                        'reason': 'Config migration is central.',
                    }
                ],
            }
        ]
    )
    scholar_provider = FakeProvider(
        [
            {
                'summary': 'Scholar summary',
                'notes': [
                    {
                        'file': 'bloom/settings.py',
                        'change_origin': 'committed',
                        'observations': ['Schema and defaults were reorganized.'],
                        'observed_risks': [],
                        'suggested_followups': ['Verify the migration intent stays consistent.'],
                    }
                ],
            }
        ]
    )
    scribe_provider = FakeProvider(
        [
            {
                'summary': 'Final summary',
                'overall_risk': 'low',
                'findings': [
                    {
                        'category': 'maintainability',
                        'severity': 'low',
                        'file': 'bloom/settings.py',
                        'change_origin': 'committed',
                        'title': 'Migration caution around settings alignment',
                        'evidence': 'Broad refactor touches config and model wiring.',
                        'explanation': 'This could drift during the migration and is worth verifying.',
                        'suggestion': 'Confirm the intended alignment after the refactor.',
                        'confidence': 'low',
                    }
                ],
                'missing_tests': [],
                'architectural_notes': [],
            }
        ]
    )

    final_result, _scout, _scholar, stage_timings = run_review_pipeline(
        scout_provider=scout_provider,
        scholar_provider=scholar_provider,
        scribe_provider=scribe_provider,
        packet=_packet(),
    )

    assert final_result.findings == []
    assert any(
        'Broad migration/refactor caution was demoted from findings' in note
        for note in final_result.architectural_notes
    )
