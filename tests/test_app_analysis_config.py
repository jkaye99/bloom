from __future__ import annotations

from pathlib import Path

import pytest

from bloom.models import ChangedFile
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


def _simple_pipeline(*, scout_provider, scholar_provider, scribe_provider, packet):
    return object(), object(), object()


def test_run_review_job_builds_and_passes_analysis_config_by_default(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.app as app_module

    changed_files = [make_changed(path="bloom/app.py", patch="patch")]
    packet = object()
    sentinel_config = object()

    settings = make_settings()
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "discover_repo_root", lambda path: tmp_path)
    monkeypatch.setattr(app_module, "current_branch", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "detect_base_ref", lambda repo_root: "main")
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref: "mbase")
    monkeypatch.setattr(app_module, "collect_changes", lambda repo_root, **kwargs: changed_files)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})

    calls: dict[str, object] = {}

    def fake_build_analysis_config(repo_root: Path, *, enabled: bool):
        calls["repo_root"] = repo_root
        calls["enabled"] = enabled
        return sentinel_config

    monkeypatch.setattr(app_module, "build_analysis_config", fake_build_analysis_config)

    def fake_build_review_packet(**kwargs):
        assert kwargs["analysis_config"] is sentinel_config
        return packet

    monkeypatch.setattr(app_module, "build_review_packet", fake_build_review_packet)
    monkeypatch.setattr(app_module, "create_provider_for_target", lambda target, settings=None: object())
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )

    run = app_module.run_review_job(repo=tmp_path, mode="branch")

    assert run.packet is packet
    assert calls == {
        "repo_root": tmp_path,
        "enabled": True,
    }


def test_run_review_job_can_disable_repo_aware_analysis_config(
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
    monkeypatch.setattr(app_module, "get_merge_base", lambda repo_root, base_ref: "mbase")
    monkeypatch.setattr(app_module, "collect_changes", lambda repo_root, **kwargs: changed_files)
    monkeypatch.setattr(app_module, "load_memory", lambda repo_root: {})
    monkeypatch.setattr(app_module, "summarize_memory", lambda state: {"runs": 0})

    calls: dict[str, object] = {}

    def fake_build_analysis_config(repo_root: Path, *, enabled: bool):
        calls["repo_root"] = repo_root
        calls["enabled"] = enabled
        return None

    monkeypatch.setattr(app_module, "build_analysis_config", fake_build_analysis_config)

    def fake_build_review_packet(**kwargs):
        assert kwargs["analysis_config"] is None
        return packet

    monkeypatch.setattr(app_module, "build_review_packet", fake_build_review_packet)
    monkeypatch.setattr(app_module, "create_provider_for_target", lambda target, settings=None: object())
    monkeypatch.setattr(app_module, "run_review_pipeline", _simple_pipeline)
    monkeypatch.setattr(
        app_module,
        "update_memory",
        lambda repo_root, state, packet_obj, result: None,
    )

    run = app_module.run_review_job(
        repo=tmp_path,
        mode="branch",
        repo_aware_analysis_config=False,
    )

    assert run.packet is packet
    assert calls == {
        "repo_root": tmp_path,
        "enabled": False,
    }
