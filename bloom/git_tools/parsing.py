from __future__ import annotations

from bloom.models import ChangedFile


def should_ignore_file(path: str, include_lockfiles: bool) -> bool:
    normalized = path.replace("\\", "/")

    if not include_lockfiles:
        lockfiles = {
            "Cargo.lock",
            "package-lock.json",
            "pnpm-lock.yaml",
            "yarn.lock",
            "poetry.lock",
            "Pipfile.lock",
            "uv.lock",
        }
        if normalized.split("/")[-1] in lockfiles:
            return True

    generated_markers = (
        "/dist/",
        "/build/",
        "/target/",
        "/node_modules/",
        "/.venv/",
        "/venv/",
        "__pycache__/",
    )
    if any(marker in normalized for marker in generated_markers):
        return True

    return False


def parse_name_status(output: str, origin: str, include_lockfiles: bool) -> list[ChangedFile]:
    files: list[ChangedFile] = []

    for line in output.splitlines():
        if not line.strip():
            continue

        parts = line.split("\t")
        status = parts[0]

        old_path: str | None = None
        path: str

        if (status.startswith("R") or status.startswith("C")) and len(parts) >= 3:
            old_path = parts[1]
            path = parts[2]
        else:
            path = parts[-1]

        if should_ignore_file(path, include_lockfiles=include_lockfiles):
            continue

        files.append(
            ChangedFile(
                path=path,
                status=status,
                patch=None,
                change_origin=origin,
                old_path=old_path,
            )
        )

    return files
