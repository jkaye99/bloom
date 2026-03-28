from __future__ import annotations

from types import SimpleNamespace

from bloom import cli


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


def test_cli_forwards_head_and_ref_mode(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_review_job(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(cli, "run_review_job", fake_run_review_job)
    monkeypatch.setattr(cli, "write_outputs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "print_summary", lambda *args, **kwargs: None)

    cli.main(["--mode", "ref", "--base", "main", "--head", "feature/test"])

    assert captured["mode"] == "ref"
    assert captured["base"] == "main"
    assert captured["head"] == "feature/test"



def test_cli_forwards_quiet(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_review_job(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(cli, "run_review_job", fake_run_review_job)
    monkeypatch.setattr(cli, "write_outputs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "print_summary", lambda *args, **kwargs: None)

    cli.main(["--quiet"])

    assert captured["quiet"] is True
