from __future__ import annotations

from pathlib import Path

import pytest

from bloom import cli
from bloom.commands.init import build_init_scaffold


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    return repo


def test_build_init_scaffold_includes_usage_guide_and_role_glossary() -> None:
    scaffold = build_init_scaffold(source_roots=["src"], test_roots=["tests"])

    assert 'source_root_candidates = ["src"]' in scaffold
    assert 'test_root_candidates = ["tests"]' in scaffold
    assert "# Available core roles:" in scaffold
    assert "# - application_entrypoint: app startup, main files, CLI entry, manage scripts" in scaffold
    assert "# Optional specialized roles:" in scaffold
    assert '# pattern = "path/to/area/**"' in scaffold
    assert '# "path/to/file" = "application_entrypoint"' in scaffold
    assert "Bloom works without this file." in scaffold
    assert "main.py" not in scaffold
    assert "main.rs" not in scaffold


def test_bloom_init_writes_detected_roots_and_usage_guide(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _make_repo(tmp_path)
    (repo / "src").mkdir()
    (repo / "tests").mkdir()

    cli.main(["init", "--repo", str(repo)])

    content = (repo / ".bloom.toml").read_text(encoding="utf-8")
    output = capsys.readouterr().out

    assert "Detected source roots: src" in output
    assert "Detected test roots: tests" in output
    assert 'source_root_candidates = ["src"]' in content
    assert 'test_root_candidates = ["tests"]' in content
    assert "# Available core roles:" in content


def test_bloom_init_refuses_to_overwrite_without_force(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    config_path = repo / ".bloom.toml"
    config_path.write_text("existing = true\n", encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        cli.main(["init", "--repo", str(repo)])

    assert "already exists. Use --force to overwrite." in str(exc_info.value)
    assert config_path.read_text(encoding="utf-8") == "existing = true\n"


def test_bloom_init_force_overwrites_existing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _make_repo(tmp_path)
    (repo / "src").mkdir()
    config_path = repo / ".bloom.toml"
    config_path.write_text("existing = true\n", encoding="utf-8")

    cli.main(["init", "--repo", str(repo), "--force"])

    output = capsys.readouterr().out
    content = config_path.read_text(encoding="utf-8")

    assert f"Overwrote {config_path}" in output
    assert 'source_root_candidates = ["src"]' in content
    assert "existing = true" not in content
