from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.app import ReviewRun, run_review_job
from bloom.git_tools import GitError
from bloom.models import ChangedFile, LlmTarget, ReviewLlmTargets
from bloom.settings import BloomSettings


def make_changed(
    *,
    path: str,
    status: str = "M",
    patch: str | None = None,
    change_origin: str = "committed",
    old_path: str | None = None,
) -> ChangedFile:
    return ChangedFile(
        path=path,
        status=status,
        patch=patch,
        change_origin=change_origin,
        old_path=old_path,
    )


def make_settings(**kwargs) -> BloomSettings:
    return BloomSettings(**kwargs)


def _simple_pipeline(*, scout_provider, scholar_provider, scribe_provider, packet, progress=None):
    return object(), object(), object(), {"scout": 0.1, "scholar": 0.2, "scribe": 0.3}


def test_run_review_job_success_with_explicit_base(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [
        make_changed(path="bloom/app.py", patch="patch", change_origin="committed"),
    ]
    packet = object()
    result = object()
    scout_result = object()
    scholar_result = object()

    scout_target = LlmTarget(provider="gemini", model="gemini-2.5-flash")
    scholar_target = LlmTarget(provider="gemini", model="gemini-2.5-pro")
    scribe_target = LlmTarget(provider="gemini", model="gemini-2.5-flash")
    llms = ReviewLlmTargets(
        scout=scout_target,
        scholar=scholar_target,
        scribe=scribe_target,
    )

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(
        app_module,
        "current_branch",
        lambda repo_root: "feature/provider-interface",
    )

    detect_called = {"value": False}

    def fake_detect_base_ref(repo_root: Path) -> str:
        detect_called["value"] = True
        return "should-not-be-used"

    monkeypatch.setattr(app_module, "detect_base_ref", fake_detect_base_ref)
    monkeypatch.setattr(
        app_module,
        "get_merge_base",
        lambda repo_root, base_ref, *, head_ref="HEAD": "merge-base-123",
    )

    def fake_collect_changes(
        repo_root: Path,
        *,
        mode: str,
        base_ref: str,
        head_ref: str,
        include_lockfiles: bool,
    ):
        assert repo_root == tmp_path
        assert mode == "branch"
        assert base_ref == "develop"
        assert head_ref == "HEAD"
        assert include_lockfiles is True
        return changed_files

    monkeypatch.setattr(app_module, "collect_changes", fake_collect_changes)

    memory_state = {"version": 1}
    memory_summary = {"runs": 2}
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: memory_state)
    monkeypatch.setattr(
        app_module,
        "summarize_memory",
        lambda state: memory_summary,
    )

    def fake_build_analysis_run(**kwargs):
        assert kwargs["repo_root"] == tmp_path
        assert kwargs["base_ref"] == "develop"
        assert kwargs["merge_base"] == "merge-base-123"
        assert kwargs["changed_files"] == changed_files
        assert kwargs["head_ref"] == "HEAD"
        assert kwargs["review_mode"] == "branch"
        assert kwargs["architectural_memory"].runs == memory_summary["runs"]
        return SimpleNamespace(packet=packet)

    monkeypatch.setattr(app_module, "build_analysis_run", fake_build_analysis_run)

    created_providers: list[tuple[str, str]] = []

    def fake_create_provider_for_target(target: LlmTarget, *, settings=None):
        created_providers.append((target.provider, target.model))
        return object()

    monkeypatch.setattr(
        app_module,
        "create_provider_for_target",
        fake_create_provider_for_target,
    )

    def fake_run_review_pipeline(*, scout_provider, scholar_provider, scribe_provider, packet, progress=None):
        assert packet is packet_obj
        assert callable(progress)
        return result, scout_result, scholar_result, {"scout": 0.1, "scholar": 0.2, "scribe": 0.3}

    packet_obj = packet
    monkeypatch.setattr(app_module, "run_review_pipeline", fake_run_review_pipeline)

    update_calls: dict[str, object] = {}

    def fake_update_memory(repo_root: Path, state: dict, packet_obj, result_obj) -> None:
        update_calls["repo_root"] = repo_root
        update_calls["state"] = state
        update_calls["packet"] = packet_obj
        update_calls["result"] = result_obj

    monkeypatch.setattr(app_module, "update_memory", fake_update_memory)

    run = run_review_job(
        repo=tmp_path,
        base="develop",
        mode="branch",
        llms=llms,
        include_lockfiles=True,
    )

    assert isinstance(run, ReviewRun)
    assert run.repo_root == tmp_path
    assert run.branch == "feature/provider-interface"
    assert run.mode == "branch"
    assert run.base_ref == "develop"
    assert run.head_ref == "HEAD"
    assert run.merge_base == "merge-base-123"
    assert run.changed_files == changed_files
    assert run.memory_runs_before == 2
    assert run.packet is packet
    assert run.result is result
    assert run.scout_result is scout_result
    assert run.scholar_result is scholar_result
    assert run.llms == llms
    assert run.stage_timings == {"scout": 0.1, "scholar": 0.2, "scribe": 0.3}
    assert run.scout_target == scout_target
    assert run.scholar_target == scholar_target
    assert run.scribe_target == scribe_target

    assert detect_called["value"] is False

    assert update_calls == {
        "repo_root": tmp_path,
        "state": memory_state,
        "packet": packet,
        "result": result,
    }

    # scout and scribe share the same LlmTarget, so provider creation is cached
    assert created_providers == [
        ("gemini", "gemini-2.5-flash"),
        ("gemini", "gemini-2.5-pro"),
    ]


def test_run_review_job_accepts_explicit_policy_injection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module
    from bloom.policy import ReviewPolicy

    changed_files = [make_changed(path="bloom/app.py", patch="patch")]
    packet = object()
    explicit_policy = ReviewPolicy(analysis_exclude_roots=["tmp"])

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "detect_base_ref", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref, *, head_ref="HEAD": "mbase")
    monkeypatch.setattr(app_module, "collect_changes", lambda repo_root, **kwargs: changed_files)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})
    monkeypatch.setattr(app_module, "resolve_review_policy", lambda repo_root, settings: (_ for _ in ()).throw(AssertionError("should not resolve policy")))

    captured: dict[str, object] = {}

    def fake_build_analysis_config(repo_root: Path, *, policy):
        captured["analysis_policy"] = policy
        return None

    def fake_build_analysis_run(**kwargs):
        captured["packet_policy"] = kwargs["policy"]
        return SimpleNamespace(packet=packet)

    monkeypatch.setattr(app_module, "build_analysis_config", fake_build_analysis_config)
    monkeypatch.setattr(app_module, "build_analysis_run", fake_build_analysis_run)
    monkeypatch.setattr(app_module, "create_provider_for_target", lambda target, settings=None: object())
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(app_module, "update_memory", lambda repo_root, state, packet_obj, result: None)

    run = run_review_job(repo=tmp_path, mode="branch", policy=explicit_policy)

    assert run.policy == explicit_policy
    assert captured == {
        "analysis_policy": explicit_policy,
        "packet_policy": explicit_policy,
    }


def test_run_review_job_uses_detected_base_for_branch_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch")]
    packet = object()

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")
    monkeypatch.setattr(app_module, "detect_base_ref", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref, *, head_ref="HEAD": "mbase")

    def fake_collect_changes(
        repo_root: Path,
        *,
        mode: str,
        base_ref: str,
        head_ref: str,
        include_lockfiles: bool,
    ):
        assert mode == "branch"
        assert base_ref == "main"
        assert head_ref == "HEAD"
        return changed_files

    monkeypatch.setattr(app_module, "collect_changes", fake_collect_changes)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})
    packet_kwargs: dict[str, object] = {}

    def fake_build_analysis_run(**kwargs):
        packet_kwargs.update(kwargs)
        return SimpleNamespace(packet=packet)

    monkeypatch.setattr(app_module, "build_analysis_run", fake_build_analysis_run)
    monkeypatch.setattr(
        app_module,
        "create_provider_for_target",
        lambda target, settings=None: object(),
    )
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )

    run = run_review_job(repo=tmp_path, mode="branch")

    assert run.base_ref == "main"
    assert run.merge_base == "mbase"


def test_run_review_job_branch_mode_reraises_git_error_when_base_detection_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")

    def fake_detect_base_ref(repo_root: Path) -> str:
        raise GitError("no base")

    monkeypatch.setattr(app_module, "detect_base_ref", fake_detect_base_ref)

    with pytest.raises(GitError) as exc_info:
        run_review_job(repo=tmp_path, mode="branch")

    assert str(exc_info.value) == "no base"


def test_run_review_job_all_mode_reraises_git_error_when_base_detection_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")

    def fake_detect_base_ref(repo_root: Path) -> str:
        raise GitError("no base")

    monkeypatch.setattr(app_module, "detect_base_ref", fake_detect_base_ref)

    with pytest.raises(GitError) as exc_info:
        run_review_job(repo=tmp_path, mode="all")

    assert str(exc_info.value) == "no base"


def test_run_review_job_staged_mode_uses_not_used_base_when_detection_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch", change_origin="staged")]
    packet = object()

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")

    def fake_detect_base_ref(repo_root: Path) -> str:
        raise GitError("no base")

    monkeypatch.setattr(app_module, "detect_base_ref", fake_detect_base_ref)

    get_merge_base_called = {"value": False}

    def fake_get_merge_base(repo_root: Path, base_ref: str, *, head_ref: str = "HEAD") -> str:
        get_merge_base_called["value"] = True
        return "should-not-happen"

    monkeypatch.setattr(app_module, "get_merge_base", fake_get_merge_base)

    def fake_collect_changes(
        repo_root: Path,
        *,
        mode: str,
        base_ref: str,
        head_ref: str,
        include_lockfiles: bool,
    ):
        assert mode == "staged"
        assert base_ref == "main"
        assert head_ref == "HEAD"
        return changed_files

    monkeypatch.setattr(app_module, "collect_changes", fake_collect_changes)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})

    def fake_build_analysis_run(**kwargs):
        assert kwargs["base_ref"] == "(not used)"
        assert kwargs["merge_base"] == "(not used)"
        return SimpleNamespace(packet=packet)

    monkeypatch.setattr(app_module, "build_analysis_run", fake_build_analysis_run)
    monkeypatch.setattr(
        app_module,
        "create_provider_for_target",
        lambda target, settings=None: object(),
    )
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )

    run = run_review_job(repo=tmp_path, mode="staged")

    assert run.base_ref == "(not used)"
    assert run.merge_base == "(not used)"
    assert get_merge_base_called["value"] is False


def test_run_review_job_unstaged_mode_uses_not_used_base_when_detection_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch", change_origin="unstaged")]
    packet = object()

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")

    def fake_detect_base_ref(repo_root: Path) -> str:
        raise GitError("no base")

    monkeypatch.setattr(app_module, "detect_base_ref", fake_detect_base_ref)

    def fake_collect_changes(
        repo_root: Path,
        *,
        mode: str,
        base_ref: str,
        head_ref: str,
        include_lockfiles: bool,
    ):
        assert mode == "unstaged"
        assert base_ref == "main"
        assert head_ref == "HEAD"
        return changed_files

    monkeypatch.setattr(app_module, "collect_changes", fake_collect_changes)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})

    def fake_build_analysis_run(**kwargs):
        assert kwargs["base_ref"] == "(not used)"
        assert kwargs["merge_base"] == "(not used)"
        return SimpleNamespace(packet=packet)

    monkeypatch.setattr(app_module, "build_analysis_run", fake_build_analysis_run)
    monkeypatch.setattr(
        app_module,
        "create_provider_for_target",
        lambda target, settings=None: object(),
    )
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )

    run = run_review_job(repo=tmp_path, mode="unstaged")

    assert run.base_ref == "(not used)"
    assert run.merge_base == "(not used)"


def test_run_review_job_raises_when_no_changed_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")
    monkeypatch.setattr(app_module, "detect_base_ref", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref, *, head_ref="HEAD": "mbase")
    monkeypatch.setattr(app_module, "collect_changes", lambda repo_root, **kwargs: [])

    with pytest.raises(SystemExit) as exc_info:
        run_review_job(repo=tmp_path, mode="branch")

    assert str(exc_info.value) == "No changed files found for mode 'branch' after filtering."


def test_run_review_job_per_stage_override(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch")]
    packet = object()

    scout_target = LlmTarget(provider="gemini", model="gemini-2.5-flash")
    scholar_target = LlmTarget(provider="gemini", model="gemini-2.5-pro")
    scribe_target = LlmTarget(provider="gemini", model="gemini-2.5-flash")
    llms = ReviewLlmTargets(
        scout=scout_target,
        scholar=scholar_target,
        scribe=scribe_target,
    )

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "detect_base_ref", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref, *, head_ref="HEAD": "mbase")
    monkeypatch.setattr(app_module, "collect_changes", lambda repo_root, **kwargs: changed_files)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})
    monkeypatch.setattr(app_module, "build_analysis_run", lambda **kwargs: SimpleNamespace(packet=packet))
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )

    created: list[tuple[str, str]] = []

    def fake_create_provider_for_target(target: LlmTarget, *, settings=None):
        created.append((target.provider, target.model))
        return object()

    monkeypatch.setattr(
        app_module,
        "create_provider_for_target",
        fake_create_provider_for_target,
    )

    run = run_review_job(
        repo=tmp_path,
        mode="branch",
        llms=llms,
    )

    # scout and scribe share the same target, so provider creation is cached
    assert created == [
        ("gemini", "gemini-2.5-flash"),
        ("gemini", "gemini-2.5-pro"),
    ]
    assert run.llms == llms
    assert run.scout_target.model == "gemini-2.5-flash"
    assert run.scholar_target.model == "gemini-2.5-pro"
    assert run.scribe_target.model == "gemini-2.5-flash"


def test_run_review_job_uses_default_llm_targets_when_not_provided(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch")]
    packet = object()

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "detect_base_ref", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref, *, head_ref="HEAD": "mbase")
    monkeypatch.setattr(app_module, "collect_changes", lambda repo_root, **kwargs: changed_files)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})
    monkeypatch.setattr(app_module, "build_analysis_run", lambda **kwargs: SimpleNamespace(packet=packet))
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )
    monkeypatch.setattr(
        app_module,
        "create_provider_for_target",
        lambda target, settings=None: object(),
    )

    run = run_review_job(repo=tmp_path, mode="branch")

    expected_llms = settings.review_llm_targets()
    assert run.llms.scout == expected_llms.scout
    assert run.llms.scholar == expected_llms.scholar
    assert run.llms.scribe == expected_llms.scribe


def test_run_review_job_ref_mode_requires_explicit_base(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")

    with pytest.raises(SystemExit) as exc_info:
        run_review_job(repo=tmp_path, mode="ref")

    assert str(exc_info.value) == "A base branch is required for ref review mode."


def test_run_review_job_threads_explicit_head_for_ref_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch", change_origin="committed")]
    packet = object()

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "feature/test")

    merge_base_calls: list[tuple[Path, str, str]] = []

    def fake_get_merge_base(repo_root: Path, base_ref: str, *, head_ref: str = "HEAD") -> str:
        merge_base_calls.append((repo_root, base_ref, head_ref))
        return "mbase"

    collect_calls: list[tuple[Path, str, str, str, bool]] = []

    def fake_collect_changes(
        repo_root: Path,
        *,
        mode: str,
        base_ref: str,
        head_ref: str,
        include_lockfiles: bool,
    ):
        collect_calls.append((repo_root, mode, base_ref, head_ref, include_lockfiles))
        return changed_files

    monkeypatch.setattr(app_module, "get_merge_base", fake_get_merge_base)
    monkeypatch.setattr(app_module, "collect_changes", fake_collect_changes)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})
    packet_kwargs: dict[str, object] = {}

    def fake_build_analysis_run(**kwargs):
        packet_kwargs.update(kwargs)
        return SimpleNamespace(packet=packet)

    monkeypatch.setattr(app_module, "build_analysis_run", fake_build_analysis_run)
    monkeypatch.setattr(app_module, "create_provider_for_target", lambda target, settings=None: object())
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(app_module, "update_memory", lambda repo_root, state, packet_obj, result: None)

    run = run_review_job(
        repo=tmp_path,
        base="main",
        head="feature/stacked",
        mode="ref",
    )

    assert run.base_ref == "main"
    assert run.head_ref == "feature/stacked"
    assert merge_base_calls == [(tmp_path, "main", "feature/stacked")]
    assert collect_calls == [(tmp_path, "ref", "main", "feature/stacked", settings.include_lockfiles)]
    assert packet_kwargs["head_ref"] == "feature/stacked"



def test_run_review_job_forwards_quiet_to_progress_reporter(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch")]
    packet = object()

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "detect_base_ref", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref, *, head_ref="HEAD": "mbase")
    monkeypatch.setattr(app_module, "collect_changes", lambda repo_root, **kwargs: changed_files)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})
    monkeypatch.setattr(app_module, "build_analysis_run", lambda **kwargs: SimpleNamespace(packet=packet))
    monkeypatch.setattr(app_module, "create_provider_for_target", lambda target, settings=None: object())
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(app_module, "update_memory", lambda repo_root, state, packet_obj, result: None)

    captured: dict[str, object] = {}

    class _Reporter:
        def __init__(self) -> None:
            self.emit = lambda event: None

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return None

    def fake_build_progress_reporter(*, quiet: bool):
        captured["quiet"] = quiet
        return _Reporter()

    monkeypatch.setattr(app_module, "build_progress_reporter", fake_build_progress_reporter)

    run = app_module.run_review_job(repo=tmp_path, mode="branch", quiet=True)

    assert captured["quiet"] is True
    assert run.stage_timings == {"scout": 0.1, "scholar": 0.2, "scribe": 0.3}
