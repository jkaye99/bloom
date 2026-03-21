from __future__ import annotations

from bloom.models import SemanticChange


def base_structural_facts(
    path: str,
    dependencies: list[str],
    dependents: list[str],
    component_score: int | None,
    component_size: int | None,
) -> dict[str, object]:
    lowered = path.lower()

    return {
        "path": path,
        "dependencies_count": len(dependencies),
        "dependents_count": len(dependents),
        "has_dependents": bool(dependents),
        "many_dependents": len(dependents) >= 5,
        "high_fan_out": len(dependencies) >= 5,
        "cyclic_component": bool(component_size and component_size > 1),
        "component_score": component_score,
        "component_size": component_size,
        "high_component_score": bool(component_score is not None and component_score >= 6),
        "runtime_orchestrator": ("runtime" in lowered or "orchestrator" in lowered),
        "configuration": ("config" in lowered),
        "entrypoint": (lowered.endswith("main.rs") or lowered.endswith("main.py")),
    }


def risk_flags(facts: dict[str, object]) -> list[str]:
    flags: list[str] = []

    if facts["has_dependents"]:
        flags.append("has_dependents")
    if facts["dependents_count"] >= 3:
        flags.append("central_file")
    if facts["high_fan_out"]:
        flags.append("high_fan_out")
    if facts["cyclic_component"]:
        flags.append("cyclic_component")
    if facts["entrypoint"]:
        flags.append("entrypoint")
    if facts["runtime_orchestrator"]:
        flags.append("runtime_orchestrator")
    if facts["configuration"]:
        flags.append("configuration")
    if facts["high_component_score"]:
        flags.append("high_component_score")

    return flags


def risk_score_and_reasoning(
    path: str,
    dependencies: list[str],
    dependents: list[str],
    component_score: int | None,
    component_size: int | None,
) -> tuple[int, list[str], list[str]]:
    score = 0
    reasons: list[str] = []

    facts = base_structural_facts(
        path,
        dependencies,
        dependents,
        component_score,
        component_size,
    )
    flags = risk_flags(facts)

    if facts["has_dependents"]:
        score += 2
        reasons.append(f"File has {facts['dependents_count']} dependents.")

    if facts["many_dependents"]:
        score += 2
        reasons.append("File is imported by many other files.")

    if facts["cyclic_component"]:
        score += 2
        reasons.append(f"File is part of a cyclic component of size {facts['component_size']}.")

    if facts["high_component_score"]:
        score += 1
        reasons.append(f"Architectural component score is {facts['component_score']}.")

    if facts["runtime_orchestrator"]:
        score += 2
        reasons.append("File name suggests runtime/orchestration responsibilities.")

    if facts["configuration"]:
        score += 1
        reasons.append("File appears to be configuration-related.")

    if facts["entrypoint"]:
        score += 1
        reasons.append("File appears to be an entrypoint.")

    if facts["high_fan_out"]:
        score += 1
        reasons.append(f"File has high fan-out with {facts['dependencies_count']} dependencies.")

    return min(score, 10), reasons, flags


def _is_annotation_only_change(change: SemanticChange) -> bool:
    """Return True if a signature_changed entry is a return-annotation addition
    only — i.e. signatures are identical after stripping everything from '->'
    onwards. Intentionally conservative: only catches return annotation additions.
    """
    if change.kind != "signature_changed":
        return False
    old = change.old_value
    new = change.new_value
    if not isinstance(old, str) or not isinstance(new, str):
        return False
    return old.split("->")[0].rstrip() == new.split("->")[0].rstrip()


def _decorator_name(raw: str) -> str:
    """Normalize '@login_required' or '@cached(ttl=60)' to 'login_required'."""
    return raw.lstrip("@").split("(")[0].lower()


_HIGH_SENSITIVITY_PATTERNS = (
    "login", "auth", "permission", "require",
    "route", "transaction", "atomic",
)

_MEDIUM_SENSITIVITY_PATTERNS = (
    "cache", "retry", "backoff", "trace",
    "instrument", "timeout", "rate_limit", "throttle",
)

# TODO: consider making these configurable (e.g. via pyproject.toml or a
# bloom config file) so patterns can be updated without a code change.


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
) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []

    facts = base_structural_facts(
        path,
        dependencies,
        dependents,
        component_score,
        component_size,
    )

    for change in semantic_changes:
        if change.kind == "signature_changed":
            if _is_annotation_only_change(change):
                score += 1
                reasons.append("Return annotation added (type hint only, no behavioral change).")
            else:
                score += 4
                reasons.append("Signature changed.")

        elif change.kind == "item_removed":
            score += 5
            reasons.append("Structural item removed.")

        elif change.kind == "item_added":
            score += 2
            reasons.append("New structural item added.")

        elif change.kind == "file_deleted":
            score += 5
            reasons.append("File deleted.")

        elif change.kind in {"decorator_added", "decorator_removed", "decorator_changed"}:
            weight, reason = _decorator_focus_weight(change.old_value, change.new_value)
            score += weight
            reasons.append(reason)

        elif change.kind == "path_changed":
            score += 1
            reasons.append("File path changed.")

    if facts["has_dependents"]:
        score += 2
        reasons.append("File has downstream consumers.")

    if facts["cyclic_component"]:
        score += 2
        reasons.append("File in cyclic architectural component.")

    if facts["runtime_orchestrator"]:
        score += 2
        reasons.append("Runtime/orchestrator file.")

    if facts["configuration"]:
        score += 1
        reasons.append("Configuration file.")

    if facts["high_component_score"]:
        score += 1
        reasons.append("Architecturally central file.")

    if patch and patch.count("\n") > 80:
        score += 1
        reasons.append("Large patch.")

    return min(score, 10), reasons
