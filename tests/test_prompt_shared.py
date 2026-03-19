from __future__ import annotations

import json

from bloom.prompts.shared import json_only_rules, join_rules, to_json


def test_to_json_formats_with_indent_and_roundtrips() -> None:
    data = {"a": 1, "b": {"c": 2}}

    text = to_json(data)

    # must be valid JSON
    loaded = json.loads(text)
    assert loaded == data

    # must be pretty formatted (indent=2)
    assert "\n" in text
    assert "  " in text


def test_json_only_rules_returns_expected_constraints() -> None:
    rules = json_only_rules()

    assert isinstance(rules, list)
    assert len(rules) >= 5

    assert "Output must be valid JSON." in rules
    assert "Do not use markdown." in rules
    assert "Return exactly one JSON object." in rules


def test_join_rules_flattens_multiple_sections() -> None:
    result = join_rules(
        ["Rule A", "Rule B"],
        ["Rule C"],
    )

    assert result == "- Rule A\n- Rule B\n- Rule C"


def test_join_rules_handles_empty_sections() -> None:
    result = join_rules(
        [],
        ["Only rule"],
        [],
    )

    assert result == "- Only rule"


def test_join_rules_returns_empty_string_when_no_rules() -> None:
    result = join_rules([], [])

    assert result == ""
