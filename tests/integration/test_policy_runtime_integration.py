from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from bloom.app import run_review_job
from bloom.models import LlmTarget, ReviewLlmTargets
from bloom.policy import classify_path, resolve_review_policy
from bloom.roles import WORKFLOW_ORCHESTRATION
from bloom.settings import BloomSettings
from tests.helpers.fixture_repos import copy_fixture_repo, init_git_repo


_UPDATED_SERVICE = (
    "def handle_request(payload: dict) -> dict:\n"
    '    return {"ok": True, "payload": payload, "v": 2}\n'
)


def test_run_review_job_resolves_and_threads_repo_local_policy_for_fixture_repo(
    monkeypatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    repo_root = copy_fixture_repo("python_service", tmp_path)
    init_git_repo(repo_root)
    (repo_root / "src" / "service.py").write_text(
        _UPDATED_SERVICE,
        encoding="utf-8",
    )

    settings = BloomSettings(
        default_llm="gemini:gemini-2.5-flash",
        settings_rules=[
            {"match_type": "glob", "pattern": "src/**", "role": "domain_logic"},
        ],
        analysis_exclude_roots=["cache"],
        analysis_exclude_globs=["**/*.snap"],
    )
    llms = ReviewLlmTargets.with_fallbacks(
        default=LlmTarget(provider="gemini", model="gemini-2.5-flash"),
    )

    captured: dict[str, object] = {}
    packet = object()
    analysis_run = SimpleNamespace(packet=packet)

    monkeypatch.setattr(
        app_module,
        "create_provider_for_target",
        lambda target, settings=None: object(),
    )
    monkeypatch.setattr(
        app_module,
        "run_review_pipeline",
        lambda **kwargs: (
            object(),
            object(),
            object(),
            {"scout": 0.1, "scholar": 0.2, "scribe": 0.3},
        ),
    )
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )

    def fake_build_analysis_config(repo_root: Path, *, policy):
        captured["analysis_repo_root"] = repo_root
        captured["analysis_policy"] = policy
        return None

    def fake_build_analysis_run(**kwargs):
        captured["packet_policy"] = kwargs["policy"]
        captured["packet_changed_files"] = kwargs["changed_files"]
        captured["packet_review_mode"] = kwargs["review_mode"]
        return analysis_run

    monkeypatch.setattr(app_module, "build_analysis_config", fake_build_analysis_config)
    monkeypatch.setattr(app_module, "build_analysis_run", fake_build_analysis_run)

    run = run_review_job(
        repo=repo_root,
        mode="unstaged",
        settings=settings,
        llms=llms,
    )

    assert run.repo_root == repo_root
    assert run.analysis_run is analysis_run
    assert run.packet is packet
    assert run.analysis_run.packet is packet
    assert run.changed_files
    assert run.memory_update_policy == "hotspots_only"

    assert captured["analysis_repo_root"] == repo_root
    assert captured["analysis_policy"] == run.policy
    assert captured["packet_policy"] == run.policy
    assert captured["packet_changed_files"] == run.changed_files
    assert captured["packet_review_mode"] == "unstaged"

    assert [rule.role for rule in run.policy.repo_rules] == ["domain_logic"]
    assert [rule.role for rule in run.policy.settings_rules] == ["domain_logic"]
    assert run.policy.analysis_exclude_roots[-2:] == ["cache", "tmp"]
    assert run.policy.analysis_exclude_globs == ["**/*.snap", "**/*.service.snap"]
    assert "src" in run.policy.source_root_candidates
    assert "tests" in run.policy.test_root_candidates
    assert classify_path("src/service.py", run.policy) == WORKFLOW_ORCHESTRATION


def test_custom_role_fixture_resolves_repo_defined_roles(tmp_path: Path) -> None:
    repo_root = copy_fixture_repo("custom_roles", tmp_path)
    init_git_repo(repo_root)

    policy = resolve_review_policy(repo_root, BloomSettings())

    assert classify_path("src/bootstrap.py", policy) == WORKFLOW_ORCHESTRATION
    assert classify_path("src/ingest/parse.py", policy) == "domain_logic"
    assert classify_path("src/serve/handler.py", policy) == "interface_layer"


def test_conflicting_rules_fixture_proves_precedence_and_first_match(tmp_path: Path) -> None:
    repo_root = copy_fixture_repo("conflicting_rules", tmp_path)
    init_git_repo(repo_root)

    settings = BloomSettings(
        settings_rules=[
            {"match_type": "glob", "pattern": "src/**", "role": "domain_logic"},
            {"match_type": "glob", "pattern": "tools/**", "role": "configuration"},
            {"match_type": "glob", "pattern": "tools/**", "role": "persistence"},
        ],
    )
    policy = resolve_review_policy(repo_root, settings)

    assert classify_path("src/special/entry.py", policy) == "application_entrypoint"
    assert classify_path("src/special/helper.py", policy) == "domain_logic"
    assert classify_path("src/other.py", policy) == "general_source"
    assert classify_path("tools/build.py", policy) == "configuration"
