from __future__ import annotations

from types import SimpleNamespace

from bloom import cli


def test_cli_forwards_default_repo_aware_analysis_config(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_review_job(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(cli, "run_review_job", fake_run_review_job)
    monkeypatch.setattr(cli, "write_outputs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "print_summary", lambda *args, **kwargs: None)

    cli.main([])

    assert captured["repo_aware_analysis_config"] is True


def test_cli_can_disable_repo_aware_analysis_config(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_review_job(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(cli, "run_review_job", fake_run_review_job)
    monkeypatch.setattr(cli, "write_outputs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "print_summary", lambda *args, **kwargs: None)

    cli.main(["--no-repo-aware-analysis-config"])

    assert captured["repo_aware_analysis_config"] is False


def test_cli_forwards_packet_profile(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_review_job(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(cli, "run_review_job", fake_run_review_job)
    monkeypatch.setattr(cli, "write_outputs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "print_summary", lambda *args, **kwargs: None)

    cli.main(["--packet-profile", "deep"])

    assert captured["packet_profile"] == "deep"
