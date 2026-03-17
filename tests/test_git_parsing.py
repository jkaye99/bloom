from __future__ import annotations

from bloom.git_tools.parsing import parse_name_status, should_ignore_file


def test_should_ignore_file_ignores_known_lockfiles_by_default() -> None:
    assert should_ignore_file("Cargo.lock", include_lockfiles=False) is True
    assert should_ignore_file("frontend/package-lock.json", include_lockfiles=False) is True
    assert should_ignore_file("frontend/pnpm-lock.yaml", include_lockfiles=False) is True
    assert should_ignore_file("frontend/yarn.lock", include_lockfiles=False) is True
    assert should_ignore_file("poetry.lock", include_lockfiles=False) is True
    assert should_ignore_file("Pipfile.lock", include_lockfiles=False) is True
    assert should_ignore_file("uv.lock", include_lockfiles=False) is True


def test_should_ignore_file_keeps_lockfiles_when_enabled() -> None:
    assert should_ignore_file("Cargo.lock", include_lockfiles=True) is False
    assert should_ignore_file("frontend/package-lock.json", include_lockfiles=True) is False
    assert should_ignore_file("poetry.lock", include_lockfiles=True) is False


def test_should_ignore_file_ignores_generated_and_vendor_like_paths() -> None:
    assert should_ignore_file("web/dist/app.js", include_lockfiles=False) is True
    assert should_ignore_file("out/build/output.txt", include_lockfiles=False) is True
    assert should_ignore_file("rust/target/debug/app", include_lockfiles=False) is True
    assert should_ignore_file("ui/node_modules/react/index.js", include_lockfiles=False) is True
    assert should_ignore_file("project/.venv/lib/site.py", include_lockfiles=False) is True
    assert should_ignore_file("project/venv/lib/site.py", include_lockfiles=False) is True
    assert should_ignore_file("pkg/__pycache__/module.cpython-312.pyc", include_lockfiles=False) is True


def test_should_ignore_file_normalizes_windows_paths() -> None:
    assert should_ignore_file(r"project\node_modules\react\index.js", include_lockfiles=False) is True
    assert should_ignore_file(r"project\.venv\Lib\site.py", include_lockfiles=False) is True
    assert should_ignore_file(r"frontend\package-lock.json", include_lockfiles=False) is True


def test_should_ignore_file_keeps_normal_source_files() -> None:
    assert should_ignore_file("src/main.py", include_lockfiles=False) is False
    assert should_ignore_file("bloom/app.py", include_lockfiles=False) is False
    assert should_ignore_file("src/configuration_notes.txt", include_lockfiles=False) is False


def test_parse_name_status_parses_basic_modified_added_and_deleted_files() -> None:
    output = "\n".join(
        [
            "M\tbloom/app.py",
            "A\tbloom/providers/factory.py",
            "D\told/file.py",
        ]
    )

    files = parse_name_status(output, origin="committed", include_lockfiles=False)

    assert len(files) == 3

    assert files[0].path == "bloom/app.py"
    assert files[0].status == "M"
    assert files[0].change_origin == "committed"
    assert files[0].old_path is None
    assert files[0].patch is None

    assert files[1].path == "bloom/providers/factory.py"
    assert files[1].status == "A"
    assert files[1].change_origin == "committed"
    assert files[1].old_path is None

    assert files[2].path == "old/file.py"
    assert files[2].status == "D"
    assert files[2].change_origin == "committed"
    assert files[2].old_path is None


def test_parse_name_status_parses_renames() -> None:
    output = "R100\told/path.py\tnew/path.py"

    files = parse_name_status(output, origin="staged", include_lockfiles=False)

    assert len(files) == 1
    assert files[0].status == "R100"
    assert files[0].path == "new/path.py"
    assert files[0].old_path == "old/path.py"
    assert files[0].change_origin == "staged"


def test_parse_name_status_parses_copies() -> None:
    output = "C075\tsrc/original.py\tsrc/copied.py"

    files = parse_name_status(output, origin="unstaged", include_lockfiles=False)

    assert len(files) == 1
    assert files[0].status == "C075"
    assert files[0].path == "src/copied.py"
    assert files[0].old_path == "src/original.py"
    assert files[0].change_origin == "unstaged"


def test_parse_name_status_skips_blank_lines() -> None:
    output = "\n\nM\tbloom/app.py\n\n"

    files = parse_name_status(output, origin="committed", include_lockfiles=False)

    assert len(files) == 1
    assert files[0].path == "bloom/app.py"


def test_parse_name_status_filters_ignored_files() -> None:
    output = "\n".join(
        [
            "M\tbloom/app.py",
            "M\tfrontend/package-lock.json",
            "M\tweb/dist/bundle.js",
            "M\trust/target/debug/app",
        ]
    )

    files = parse_name_status(output, origin="committed", include_lockfiles=False)

    assert len(files) == 1
    assert files[0].path == "bloom/app.py"


def test_parse_name_status_keeps_lockfiles_when_enabled() -> None:
    output = "\n".join(
        [
            "M\tfrontend/package-lock.json",
            "M\tCargo.lock",
        ]
    )

    files = parse_name_status(output, origin="committed", include_lockfiles=True)

    assert len(files) == 2
    assert files[0].path == "frontend/package-lock.json"
    assert files[1].path == "Cargo.lock"


def test_parse_name_status_uses_last_field_for_non_rename_status() -> None:
    output = "M\tpath/with\tunexpected\tsegments.py"

    files = parse_name_status(output, origin="committed", include_lockfiles=False)

    assert len(files) == 1
    assert files[0].status == "M"
    assert files[0].path == "segments.py"
    assert files[0].old_path is None


def test_parse_name_status_falls_back_to_last_field_when_rename_shape_is_incomplete() -> None:
    output = "R100\tonly_old_path.py"

    files = parse_name_status(output, origin="committed", include_lockfiles=False)

    assert len(files) == 1
    assert files[0].status == "R100"
    assert files[0].path == "only_old_path.py"
    assert files[0].old_path is None
