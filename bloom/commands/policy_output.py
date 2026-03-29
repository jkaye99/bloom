from __future__ import annotations

from collections.abc import Iterable

from bloom.policy import ClassificationResult


def print_rule_section(title: str, rules: Iterable, source: str) -> None:
    print(f"{title} (from {source}):")
    rules = list(rules)
    if not rules:
        print("  (none)")
        print()
        return

    for rule in rules:
        print(f"  {rule.match_type}  {rule.pattern}  ->  {rule.role}")
    print()


def print_mapping_section(title: str, mapping: dict[str, str], source: str) -> None:
    print(f"{title} (from {source}):")
    if not mapping:
        print("  (none)")
        print()
        return

    for path, role in mapping.items():
        print(f"  {path} -> {role}")
    print()


def print_list_section(title: str, values: list[str], source: str) -> None:
    print(f"{title} (from {source}):")
    if not values:
        print("  (none)")
        print()
        return

    for value in values:
        print(f"  {value}")
    print()


def print_classification(result: ClassificationResult) -> None:
    print(f"Path:   {result.normalized_path}")
    print(f"Role:   {result.role}")
    print(f"Tier:   {result.tier}")

    if result.matched_rule is not None:
        print(
            f"Rule:   {result.matched_rule.match_type}  "
            f"{result.matched_rule.pattern}  ->  {result.matched_rule.role}"
        )
    elif result.exact_override_path is not None:
        print(f"Rule:   exact  {result.exact_override_path}  ->  {result.role}")
    else:
        print("Rule:   fallback  (no explicit rule matched)  ->  general_source")


def suggest_policy_template(path: str, result: ClassificationResult) -> None:
    if result.tier in {"exact_path_overrides", "repo_rules", "settings_rules"}:
        return

    normalized_path = result.normalized_path
    parent = normalized_path.rsplit("/", 1)[0] if "/" in normalized_path else ""

    print()
    if result.tier == "fallback" and result.role == "general_source":
        print("No policy template suggested.")
        print("  Bloom is treating this as ordinary source by default.")
        print("  Add a repo rule or exact override only if you want a more specific role.")
        return

    print("Suggested policy template:")
    if parent:
        print("  If files in this area should share the same role, add a repo rule like:")
        print()
        print("  [[repo_rules]]")
        print('  match_type = "glob"')
        print(f'  pattern = "{parent}/**"')
        print(f'  role = "{result.role}"')
        print()
        print("  Or use an exact override if only this file should be different:")
        print()
    else:
        print("  Use an exact override if this file should have a more specific role:")
        print()

    print("  [exact_path_overrides]")
    print(f'  "{normalized_path}" = "{result.role}"')
