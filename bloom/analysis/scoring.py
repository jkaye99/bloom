from __future__ import annotations

from bloom.models import FileRole, SemanticChange
from bloom.roles import PACKAGE_BOUNDARY, TEST_SUPPORT


def is_probable_test_path(path: str) -> bool:
    """Best-effort test-file detection using generic filename/path patterns.

    This should stay intentionally broad but portable across repos.
    """
    lowered = path.lower()
    parts = lowered.split("/")
    filename = parts[-1] if parts else lowered

    return (
        lowered.startswith("tests/")
        or "/tests/" in lowered
        or filename.startswith("test_")
        or filename.endswith("_test.py")
        or filename.endswith(".spec.ts")
        or filename.endswith(".spec.tsx")
        or filename.endswith(".spec.js")
        or filename.endswith(".spec.jsx")
        or filename.endswith(".test.ts")
        or filename.endswith(".test.tsx")
        or filename.endswith(".test.js")
        or filename.endswith(".test.jsx")
        or filename == "conftest.py"
        or "tests" in parts
        or "test" in parts
    )


def _filename(path: str) -> str:
    return path.lower().rsplit("/", 1)[-1]


def _is_entrypoint_filename(filename: str) -> bool:
    return filename in {
        "__main__.py",
        "main.py",
        "main.rs",
        "main.go",
        "main.ts",
        "main.js",
        "main.jsx",
        "main.tsx",
        "manage.py",
        "cli.py",
        "cli.rs",
    }


def _is_configuration_filename(filename: str) -> bool:
    return any(
        token in filename
        for token in (
            "config",
            "settings",
            "options",
            "defaults",
            "env",
            "environment",
        )
    )


def _is_package_boundary_filename(filename: str) -> bool:
    return filename in {
        "__init__.py",
        "mod.rs",
        "index.ts",
        "index.tsx",
        "index.js",
        "index.jsx",
    }


def _is_test_file(path: str, file_role: FileRole | None = None) -> bool:
    if file_role is not None:
        return file_role == TEST_SUPPORT
    return is_probable_test_path(path)


def base_structural_facts(
    path: str,
    dependencies: list[str],
    dependents: list[str],
    component_score: int | None,
    component_size: int | None,
    *,
    file_role: FileRole | None = None,
) -> dict[str, object]:
    """Compute generic structural facts.

    This function should remain repo-agnostic. It captures universal-ish
    properties that can be used as weak amplifiers, not primary evidence.
    """
    filename = _filename(path)
    is_test = _is_test_file(path, file_role=file_role)

    return {
        "path": path,
        "filename": filename,
        "dependencies_count": len(dependencies),
        "dependents_count": len(dependents),
        "has_dependents": bool(dependents),
        "many_dependents": len(dependents) >= 5,
        "high_fan_out": len(dependencies) >= 5,
        "cyclic_component": bool(component_size and component_size > 1),
        "component_score": component_score,
        "component_size": component_size,
        "high_component_score": bool(component_score is not None and component_score >= 6),
        "entrypoint": _is_entrypoint_filename(filename),
        "configuration": _is_configuration_filename(filename),
        PACKAGE_BOUNDARY: _is_package_boundary_filename(filename),
        "is_test_file": is_test,
    }


def risk_flags(facts: dict[str, object]) -> list[str]:
    """Return coarse structural risk flags.

    These flags are intentionally broad and explain why a file may deserve
    attention, but they are not proof of a defect.
    """
    flags: list[str] = []

    if facts["has_dependents"]:
        flags.append("has_dependents")
    if facts["dependents_count"] >= 3 and not facts["is_test_file"]:
        flags.append("central_file")
    if facts["high_fan_out"]:
        flags.append("high_fan_out")
    if facts["cyclic_component"]:
        flags.append("cyclic_component")
    if facts["entrypoint"]:
        flags.append("entrypoint")
    if facts["configuration"]:
        flags.append("configuration")
    if facts["high_component_score"]:
        flags.append("high_component_score")
    if facts["package_boundary"]:
        flags.append(PACKAGE_BOUNDARY)
    if facts["is_test_file"]:
        flags.append("test_file")

    return flags


def risk_score_and_reasoning(
    path: str,
    dependencies: list[str],
    dependents: list[str],
    component_score: int | None,
    component_size: int | None,
    *,
    file_role: FileRole | None = None,
) -> tuple[int, list[str], list[str]]:
    """Compute a structural risk score.

    This score is intentionally modest and generic. It should help surface
    files that matter architecturally, but it should not overpower semantic
    evidence downstream.
    """
    score = 0
    reasons: list[str] = []

    facts = base_structural_facts(
        path,
        dependencies,
        dependents,
        component_score,
        component_size,
        file_role=file_role,
    )
    flags = risk_flags(facts)

    if facts["has_dependents"]:
        score += 1
        reasons.append(f"File has {facts['dependents_count']} dependents.")

    if facts["many_dependents"]:
        score += 1
        reasons.append("File is imported by many other files.")

    if facts["cyclic_component"]:
        score += 1
        reasons.append(
            f"File is part of a cyclic component of size {facts['component_size']}."
        )

    if facts["high_component_score"] and not facts["is_test_file"]:
        score += 1
        reasons.append(f"Architectural component score is {facts['component_score']}.")

    if facts["entrypoint"]:
        score += 1
        reasons.append("File appears to be an entrypoint or execution boundary.")

    if facts["configuration"]:
        score += 1
        reasons.append("File appears to be configuration-related.")

    if facts["package_boundary"]:
        score += 1
        reasons.append("File appears to define a package/module boundary.")

    if facts["high_fan_out"] and not facts["is_test_file"]:
        score += 1
        reasons.append(
            f"File has high fan-out with {facts['dependencies_count']} dependencies."
        )

    if facts["is_test_file"]:
        score = max(0, score - 2)
        reasons.append(
            "Test/supporting file; structural centrality is less likely to represent production risk."
        )

    return min(score, 10), reasons, flags


def _split_top_level_params(params: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    depth = 0

    for ch in params:
        if ch in "([{" :
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)

        if ch == "," and depth == 0:
            part = "".join(current).strip()
            if part:
                parts.append(part)
            current = []
            continue

        current.append(ch)

    tail = "".join(current).strip()
    if tail:
        parts.append(tail)

    return parts


def is_annotation_only_change(change: SemanticChange) -> bool:
    """Return True if a signature change appears to be annotation-only.

    This is intentionally conservative:
    - return annotation changes
    - simple parameter annotation changes where names/defaults are unchanged
    """
    if change.kind != "signature_changed":
        return False

    old = change.old_value
    new = change.new_value
    if not isinstance(old, str) or not isinstance(new, str):
        return False

    old_no_return = old.split("->")[0].rstrip()
    new_no_return = new.split("->")[0].rstrip()
    if old_no_return == new_no_return:
        return True

    def _strip_param_annotations(signature: str) -> str:
        try:
            prefix, rest = signature.split("(", 1)
            params, suffix = rest.rsplit(")", 1)
        except ValueError:
            return signature

        stripped_params: list[str] = []
        for raw_param in _split_top_level_params(params):
            part = raw_param.strip()
            if not part:
                continue

            if ":" in part:
                left, right = part.split(":", 1)
                if "=" in right:
                    _, default = right.split("=", 1)
                    part = f"{left.strip()}={default.strip()}"
                else:
                    part = left.strip()

            stripped_params.append(part)

        normalized = ", ".join(stripped_params)
        return f"{prefix}({normalized}){suffix}".rstrip()

    return _strip_param_annotations(old_no_return) == _strip_param_annotations(
        new_no_return
    )


def _decorator_name(raw: str) -> str:
    """Normalize '@login_required' or '@cached(ttl=60)' to 'login_required'."""
    return raw.lstrip("@").split("(")[0].lower()


_HIGH_SENSITIVITY_PATTERNS = (
    "login",
    "auth",
    "permission",
    "require",
    "route",
    "transaction",
    "atomic",
)

_MEDIUM_SENSITIVITY_PATTERNS = (
    "cache",
    "retry",
    "backoff",
    "trace",
    "instrument",
    "timeout",
    "rate_limit",
    "throttle",
)


def _as_decorator_tuple(value: str | tuple[str, ...] | None) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, tuple):
        return value
    return (value,)


def _decorator_focus_weight(
    old_value: str | tuple[str, ...] | None,
    new_value: str | tuple[str, ...] | None,
) -> tuple[int, str]:
    combined = _as_decorator_tuple(old_value) + _as_decorator_tuple(new_value)
    names = [_decorator_name(d) for d in combined]

    if any(
        pattern in name
        for name in names
        for pattern in _HIGH_SENSITIVITY_PATTERNS
    ):
        return 4, "Sensitive decorator semantics changed."

    if any(
        pattern in name
        for name in names
        for pattern in _MEDIUM_SENSITIVITY_PATTERNS
    ):
        return 3, "Behavioral decorator semantics changed."

    return 2, "Decorator semantics changed."


def review_focus_score(
    path: str,
    semantic_changes: list[SemanticChange],
    dependencies: list[str],
    dependents: list[str],
    component_score: int | None,
    component_size: int | None,
    patch: str | None,
    *,
    file_role: FileRole | None = None,
) -> tuple[int, list[str]]:
    """Compute review focus based primarily on semantic evidence.

    Design goals:
    - semantic changes drive the score
    - structural facts amplify, but do not replace, evidence
    - test/supporting files are slightly damped
    """
    score = 0
    reasons: list[str] = []

    facts = base_structural_facts(
        path,
        dependencies,
        dependents,
        component_score,
        component_size,
        file_role=file_role,
    )

    has_any_semantic_change = bool(semantic_changes)
    has_strong_behavioral_change = False

    for change in semantic_changes:
        if change.kind == "signature_changed":
            if is_annotation_only_change(change):
                score += 1
                reasons.append("Annotation-only signature change.")
            else:
                score += 4
                reasons.append("Signature changed.")
                has_strong_behavioral_change = True

        elif change.kind == "item_removed":
            score += 5
            reasons.append("Structural item removed.")
            has_strong_behavioral_change = True

        elif change.kind == "item_added":
            score += 2
            reasons.append("New structural item added.")

        elif change.kind == "file_deleted":
            score += 5
            reasons.append("File deleted.")
            has_strong_behavioral_change = True

        elif change.kind in {
            "decorator_added",
            "decorator_removed",
            "decorator_changed",
        }:
            weight, reason = _decorator_focus_weight(change.old_value, change.new_value)
            score += weight
            reasons.append(reason)
            has_strong_behavioral_change = True

        elif change.kind == "path_changed":
            score += 2
            reasons.append("File path changed.")

    # Structural/contextual factors amplify concrete evidence.
    if has_any_semantic_change and facts["has_dependents"] and not facts["is_test_file"]:
        score += 1
        reasons.append("File has downstream consumers.")

    if has_any_semantic_change and facts["cyclic_component"] and not facts["is_test_file"]:
        score += 1
        reasons.append("File is in a cyclic architectural component.")

    if has_any_semantic_change and facts["entrypoint"]:
        score += 1
        reasons.append("Entrypoint or execution-boundary file.")

    if has_any_semantic_change and facts["configuration"]:
        score += 1
        reasons.append("Configuration-related file.")

    if has_any_semantic_change and facts["package_boundary"]:
        score += 1
        reasons.append("Package/module boundary file.")

    if has_any_semantic_change and facts["high_component_score"] and not facts["is_test_file"]:
        score += 1
        reasons.append("Architecturally central file.")

    if patch and patch.count("\n") > 80:
        score += 1
        reasons.append("Large patch.")

    if facts["is_test_file"]:
        if has_strong_behavioral_change:
            score = max(0, score - 1)
            reasons.append("Test/supporting file; source changes usually deserve review first.")
        else:
            score = max(0, score - 2)
            reasons.append("Test/supporting file; prioritize source files first.")

    return min(score, 10), reasons
