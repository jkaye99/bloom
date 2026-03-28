from __future__ import annotations

from pathlib import Path

import pytest

from bloom.git_tools.refs import (
    GitError,
    current_branch,
    detect_base_ref,
    discover_repo_root,
    get_merge_base,
    local_branch_exists,
    remote_branch_exists,
    run_git,
)


class FakeCompletedProcess:
    def __init__(self, *, returncode: int, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_run_git_returns_stripped_stdout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run(cmd, cwd, check, capture_output, text):
        assert cmd == ["git", "status", "--short"]
        assert cwd == tmp_path
        assert check is False
        assert capture_output is True
        assert text is True
        return FakeCompletedProcess(returncode=0, stdout="  ok \n")

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    result = run_git(tmp_path, "status", "--short")

    assert result == "ok"


def test_run_git_raises_git_error_with_stderr(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run(cmd, cwd, check, capture_output, text):
        return FakeCompletedProcess(returncode=1, stderr="fatal: bad revision")

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    with pytest.raises(GitError) as exc_info:
        run_git(tmp_path, "rev-parse", "HEAD")

    assert str(exc_info.value) == "fatal: bad revision"


def test_run_git_raises_git_error_with_fallback_message_when_stderr_empty(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run(cmd, cwd, check, capture_output, text):
        return FakeCompletedProcess(returncode=1, stderr="")

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    with pytest.raises(GitError) as exc_info:
        run_git(tmp_path, "merge-base", "HEAD", "main")

    assert str(exc_info.value) == "git merge-base HEAD main failed"


def test_discover_repo_root_returns_current_directory_when_git_exists(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()

    result = discover_repo_root(tmp_path)

    assert result == tmp_path.resolve()


def test_discover_repo_root_walks_up_from_nested_directory(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    nested = tmp_path / "a" / "b" / "c"
    nested.mkdir(parents=True)

    result = discover_repo_root(nested)

    assert result == tmp_path.resolve()


def test_discover_repo_root_uses_parent_when_start_is_file(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    nested_dir = tmp_path / "src"
    nested_dir.mkdir()
    file_path = nested_dir / "main.py"
    file_path.write_text("print('hi')", encoding="utf-8")

    result = discover_repo_root(file_path)

    assert result == tmp_path.resolve()


def test_discover_repo_root_raises_when_no_repo_found(tmp_path: Path) -> None:
    nested = tmp_path / "x" / "y"
    nested.mkdir(parents=True)

    with pytest.raises(GitError) as exc_info:
        discover_repo_root(nested)

    assert str(exc_info.value) == "Could not find a git repository root from the current path."


def test_current_branch_delegates_to_run_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == ("branch", "--show-current")
        return "feature/provider-interface"

    monkeypatch.setattr(refs_module, "run_git", fake_run_git)

    result = current_branch(tmp_path)

    assert result == "feature/provider-interface"


def test_local_branch_exists_returns_true_when_git_show_ref_succeeds(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run(cmd, cwd, check, capture_output, text):
        assert cmd == ["git", "show-ref", "--verify", "--quiet", "refs/heads/main"]
        assert cwd == tmp_path
        return FakeCompletedProcess(returncode=0)

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    assert local_branch_exists(tmp_path, "main") is True


def test_local_branch_exists_returns_false_when_git_show_ref_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run(cmd, cwd, check, capture_output, text):
        return FakeCompletedProcess(returncode=1)

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    assert local_branch_exists(tmp_path, "main") is False


def test_remote_branch_exists_returns_true_when_git_show_ref_succeeds(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run(cmd, cwd, check, capture_output, text):
        assert cmd == ["git", "show-ref", "--verify", "--quiet", "refs/remotes/origin/main"]
        assert cwd == tmp_path
        return FakeCompletedProcess(returncode=0)

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    assert remote_branch_exists(tmp_path, "main") is True


def test_remote_branch_exists_returns_false_when_git_show_ref_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run(cmd, cwd, check, capture_output, text):
        return FakeCompletedProcess(returncode=1)

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    assert remote_branch_exists(tmp_path, "main") is False


def test_detect_base_ref_prefers_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    monkeypatch.setattr(refs_module, "local_branch_exists", lambda repo_root, name: name == "main")
    monkeypatch.setattr(refs_module, "remote_branch_exists", lambda repo_root, name: False)

    result = detect_base_ref(tmp_path)

    assert result == "main"


def test_detect_base_ref_falls_back_to_master(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    monkeypatch.setattr(refs_module, "local_branch_exists", lambda repo_root, name: name == "master")
    monkeypatch.setattr(refs_module, "remote_branch_exists", lambda repo_root, name: False)

    result = detect_base_ref(tmp_path)

    assert result == "master"


def test_detect_base_ref_uses_upstream_origin_branch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    monkeypatch.setattr(refs_module, "local_branch_exists", lambda repo_root, name: False)
    monkeypatch.setattr(refs_module, "remote_branch_exists", lambda repo_root, name: False)

    def fake_run(cmd, cwd, check, capture_output, text):
        assert cmd == ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"]
        assert cwd == tmp_path
        return FakeCompletedProcess(returncode=0, stdout="origin/develop\n")

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    result = detect_base_ref(tmp_path)

    assert result == "develop"


def test_detect_base_ref_uses_non_origin_upstream_verbatim(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.refs as refs_module

    monkeypatch.setattr(refs_module, "local_branch_exists", lambda repo_root, name: False)
    monkeypatch.setattr(refs_module, "remote_branch_exists", lambda repo_root, name: False)

    def fake_run(cmd, cwd, check, capture_output, text):
        return FakeCompletedProcess(returncode=0, stdout="upstream/custom-branch\n")

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    result = detect_base_ref(tmp_path)

    assert result == "upstream/custom-branch"


def test_detect_base_ref_raises_when_no_main_master_or_upstream(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.refs as refs_module

    monkeypatch.setattr(refs_module, "local_branch_exists", lambda repo_root, name: False)
    monkeypatch.setattr(refs_module, "remote_branch_exists", lambda repo_root, name: False)

    def fake_run(cmd, cwd, check, capture_output, text):
        return FakeCompletedProcess(returncode=1, stderr="no upstream")

    monkeypatch.setattr(refs_module.subprocess, "run", fake_run)

    with pytest.raises(GitError) as exc_info:
        detect_base_ref(tmp_path)

    assert str(exc_info.value) == (
        "Could not determine a base branch automatically. Use --base to specify one explicitly."
    )


def test_get_merge_base_delegates_to_run_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == ("merge-base", "HEAD", "main")
        return "abc123"

    monkeypatch.setattr(refs_module, "run_git", fake_run_git)

    result = get_merge_base(tmp_path, "main")

    assert result == "abc123"


def test_get_merge_base_uses_explicit_head_ref(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.refs as refs_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == ("merge-base", "feature/stacked", "main")
        return "def456"

    monkeypatch.setattr(refs_module, "run_git", fake_run_git)

    result = get_merge_base(tmp_path, "main", head_ref="feature/stacked")

    assert result == "def456"
