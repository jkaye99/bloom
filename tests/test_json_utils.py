from __future__ import annotations

from bloom.providers.json_utils import (
    extract_balanced_json_object,
    extract_fenced_json,
    try_parse_json,
)


def test_try_parse_json_parses_direct_json_object() -> None:
    text = '{"summary": "ok", "count": 2}'
    parsed = try_parse_json(text)
    assert parsed == {"summary": "ok", "count": 2}


def test_try_parse_json_parses_fenced_json_object() -> None:
    text = """
Some prose before.

```json
{"summary": "ok", "count": 2}
```

Some prose after.
"""
    parsed = try_parse_json(text)
    assert parsed == {"summary": "ok", "count": 2}


def test_try_parse_json_parses_balanced_json_object_from_mixed_text() -> None:
    text = 'Here is the result: {"summary": "ok", "count": 2} trailing prose'
    parsed = try_parse_json(text)
    assert parsed == {"summary": "ok", "count": 2}


def test_try_parse_json_returns_none_for_non_json_text() -> None:
    text = "this is not json at all"
    parsed = try_parse_json(text)
    assert parsed is None


def test_extract_fenced_json_returns_inner_object() -> None:
    text = """
```json
{"hello": "world"}
```
"""
    extracted = extract_fenced_json(text)
    assert extracted == '{"hello": "world"}'


def test_extract_fenced_json_returns_none_when_missing() -> None:
    text = '{"hello": "world"}'
    extracted = extract_fenced_json(text)
    assert extracted is None


def test_extract_balanced_json_object_handles_nested_objects() -> None:
    text = 'prefix {"outer": {"inner": 1}, "value": 2} suffix'
    extracted = extract_balanced_json_object(text)
    assert extracted == '{"outer": {"inner": 1}, "value": 2}'


def test_extract_balanced_json_object_ignores_braces_inside_strings() -> None:
    text = 'prefix {"message": "brace } inside string", "value": 2} suffix'
    extracted = extract_balanced_json_object(text)
    assert extracted == '{"message": "brace } inside string", "value": 2}'


def test_extract_balanced_json_object_returns_none_when_missing() -> None:
    text = "no braces here"
    extracted = extract_balanced_json_object(text)
    assert extracted is None
