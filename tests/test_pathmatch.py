from __future__ import annotations

from bloom.pathmatch import glob_match, normalize_repo_relative_path, regex_search


def test_normalize_repo_relative_path_uses_forward_slashes() -> None:
    assert normalize_repo_relative_path(r".\\src\\app.py") == "src/app.py"


def test_normalize_repo_relative_path_collapses_redundant_segments() -> None:
    assert normalize_repo_relative_path("src//pkg/./module.py") == "src/pkg/module.py"


def test_glob_match_supports_globstar() -> None:
    assert glob_match("src/pkg/tests/test_api.py", "**/tests/*.py") is True


def test_glob_match_is_repo_relative() -> None:
    assert glob_match("tests/test_service.py", "tests/**/*.py") is True
    assert glob_match("src/tests/test_service.py", "tests/**/*.py") is False


def test_glob_match_trusts_pre_normalized_input() -> None:
    normalized_path = normalize_repo_relative_path(r".\\src\\pkg\\tests\\test_api.py")
    normalized_pattern = normalize_repo_relative_path(r".\\**\\tests\\*.py")

    assert glob_match(normalized_path, normalized_pattern) is True


def test_regex_search_uses_search_semantics() -> None:
    assert regex_search("src/providers/openai.py", r"providers") is True
    assert regex_search("src/providers/openai.py", r"^providers") is False


def test_regex_search_trusts_pre_normalized_input() -> None:
    normalized_path = normalize_repo_relative_path(r".\\src\\providers\\openai.py")

    assert regex_search(normalized_path, r"providers") is True
    assert regex_search(normalized_path, r"^providers") is False
