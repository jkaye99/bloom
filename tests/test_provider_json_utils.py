from __future__ import annotations

import pytest

from bloom.providers.config import NativeJsonMode, PromptOnlyJsonMode
from bloom.providers.errors import ProviderResponseError
from bloom.providers.json_utils import (
    build_repair_prompt,
    extract_balanced_json_object,
    extract_fenced_json,
    format_validation_error,
    generate_json_with_repair,
    try_parse_json,
    validate_model_payload,
)
from bloom.schema import BloomModel


class ExamplePayload(BloomModel):
    count: int


def test_try_parse_json_accepts_plain_json_object() -> None:
    assert try_parse_json('{"count": 2}') == {"count": 2}


def test_try_parse_json_extracts_fenced_json_object() -> None:
    text = 'Here you go:\n```json\n{"count": 2}\n```'
    assert try_parse_json(text) == {"count": 2}


def test_try_parse_json_extracts_balanced_json_object_from_prose() -> None:
    text = 'Result: {"count": 2, "nested": {"ok": true}} thanks.'
    assert try_parse_json(text) == {"count": 2, "nested": {"ok": True}}


def test_try_parse_json_returns_none_for_non_object_json() -> None:
    assert try_parse_json('[1, 2, 3]') is None


def test_try_parse_json_returns_none_for_invalid_json() -> None:
    assert try_parse_json('not json') is None


def test_extract_fenced_json_returns_inner_object() -> None:
    text = '```json\n{"count": 2}\n```'
    assert extract_fenced_json(text) == '{"count": 2}'


def test_extract_fenced_json_returns_none_when_missing() -> None:
    assert extract_fenced_json('plain text only') is None


def test_extract_balanced_json_object_returns_first_complete_object() -> None:
    text = 'prefix {"a": 1, "b": {"c": 2}} suffix {"ignored": true}'
    assert extract_balanced_json_object(text) == '{"a": 1, "b": {"c": 2}}'


def test_extract_balanced_json_object_handles_braces_inside_strings() -> None:
    text = 'prefix {"message": "brace: } still string", "ok": true} suffix'
    assert (
        extract_balanced_json_object(text)
        == '{"message": "brace: } still string", "ok": true}'
    )


def test_extract_balanced_json_object_returns_none_for_unclosed_object() -> None:
    assert extract_balanced_json_object('prefix {"count": 2') is None


def test_build_repair_prompt_truncates_previous_response() -> None:
    long_text = 'x' * 5000
    prompt = build_repair_prompt(long_text, max_repair_response_chars=50)
    assert 'Previous response:\n' + ('x' * 50) in prompt
    assert long_text not in prompt


def test_generate_json_with_repair_returns_first_parseable_response() -> None:
    calls: list[tuple[str, str, bool]] = []

    def fake_generate(system_prompt: str, user_prompt: str, native_json_mode: bool) -> str:
        calls.append((system_prompt, user_prompt, native_json_mode))
        return '{"count": 2}'

    result = generate_json_with_repair(
        system_prompt='SYSTEM',
        user_prompt='USER',
        json_mode=PromptOnlyJsonMode(),
        generate_text=fake_generate,
        retry_failure_message='bad json',
    )

    assert result == {"count": 2}
    assert calls == [('SYSTEM', 'USER', False)]


def test_generate_json_with_repair_uses_native_mode_then_plain_retry() -> None:
    calls: list[tuple[str, str, bool]] = []

    def fake_generate(system_prompt: str, user_prompt: str, native_json_mode: bool) -> str:
        calls.append((system_prompt, user_prompt, native_json_mode))
        if len(calls) == 1:
            return 'not json'
        return '{"count": 2}'

    result = generate_json_with_repair(
        system_prompt='SYSTEM',
        user_prompt='USER',
        json_mode=NativeJsonMode(),
        generate_text=fake_generate,
        retry_failure_message='bad json',
    )

    assert result == {"count": 2}
    assert calls[0] == ('SYSTEM', 'USER', True)
    assert calls[1][0] == 'SYSTEM'
    assert calls[1][2] is False
    assert calls[1][1].startswith('Reformat your previous response into valid JSON only.')


def test_generate_json_with_repair_raises_without_retry_when_disabled() -> None:
    class NoRepairMode:
        supports_native_json_mode = False
        uses_repair_prompt = False

    with pytest.raises(ProviderResponseError) as exc_info:
        generate_json_with_repair(
            system_prompt='SYSTEM',
            user_prompt='USER',
            json_mode=NoRepairMode(),
            generate_text=lambda *_: 'still not json',
            retry_failure_message='bad json',
        )

    assert 'bad json' in str(exc_info.value)
    assert 'First response:\nstill not json' in str(exc_info.value)


def test_generate_json_with_repair_raises_after_failed_repair() -> None:
    responses = iter(['not json', 'still not json'])

    with pytest.raises(ProviderResponseError) as exc_info:
        generate_json_with_repair(
            system_prompt='SYSTEM',
            user_prompt='USER',
            json_mode=PromptOnlyJsonMode(),
            generate_text=lambda *_: next(responses),
            retry_failure_message='bad json',
        )

    message = str(exc_info.value)
    assert 'bad json' in message
    assert 'First response:\nnot json' in message
    assert 'Retry response:\nstill not json' in message


def test_format_validation_error_renders_field_paths() -> None:
    with pytest.raises(Exception) as exc_info:
        ExamplePayload.model_validate({'count': None})

    message = format_validation_error(exc_info.value)
    assert 'count' in message


def test_validate_model_payload_remains_strict() -> None:
    with pytest.raises(ProviderResponseError) as exc_info:
        validate_model_payload(
            ExamplePayload,
            {'count': '2'},
            stage_name='scout',
        )

    message = str(exc_info.value)
    assert 'Scout response did not match expected schema.' in message
    assert 'count' in message


def test_validate_model_payload_accepts_correct_typed_payload() -> None:
    payload = validate_model_payload(
        ExamplePayload,
        {'count': 2},
        stage_name='scout',
    )

    assert payload == ExamplePayload(count=2)
