from __future__ import annotations

from bloom.prompts.scholar_spec import SCHOLAR_SYSTEM_PROMPT, scholar_rules
from bloom.prompts.scribe_spec import SCRIBE_SYSTEM_PROMPT, scribe_rules


def test_scholar_prompt_demotes_generic_migration_risks() -> None:
    assert 'Generic migration, config-alignment, or broad refactor worries belong in observations or suggested_followups' in SCHOLAR_SYSTEM_PROMPT
    assert 'Low-confidence broad cautions about model/config/settings/provider migrations should default to suggested_followups, not observed_risks.' in SCHOLAR_SYSTEM_PROMPT
    assert 'Generic migration/config-alignment/refactor worries should go to observations or suggested_followups unless the packet shows a visible mismatch, risky behavior path, or missing required evidence.' in scholar_rules()


def test_scribe_prompt_demotes_generic_migration_findings() -> None:
    assert 'Generic migration, refactor, model/config/settings alignment, or broad caution language should default to architectural_notes rather than findings' in SCRIBE_SYSTEM_PROMPT
    assert 'Low-confidence broad cautions about migrations should be demoted unless the packet points to a specific failure mode that a reviewer can inspect.' in SCRIBE_SYSTEM_PROMPT
    rules = scribe_rules()
    assert 'Generic migration/refactor/model-config alignment concerns should default to architectural_notes unless the packet shows a visible mismatch, risky behavior path, or genuinely missing evidence.' in rules
    assert 'Low-confidence broad cautions about migrations should not become findings unless the packet points to a specific failure mode the reviewer can inspect.' in rules
