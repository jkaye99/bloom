from __future__ import annotations

from types import SimpleNamespace

import pytest

from bloom.providers.errors import ProviderResponseError
from bloom.providers.gemini import GeminiProvider


class FakeGenerateContentConfig:
    def __init__(self, *, system_instruction: str) -> None:
        self.system_instruction = system_instruction


class FakeModelsAPI:
    def __init__(self, responses: list[object]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    def generate_content(self, *, model: str, contents: str, config: object) -> object:
        self.calls.append(
            {
                "model": model,
                "contents": contents,
                "config": config,
            }
        )
        return self._responses.pop(0)


class FakeClient:
    def __init__(self, responses: list[object]) -> None:
        self.models = FakeModelsAPI(responses)


def make_provider(monkeypatch: pytest.MonkeyPatch, responses: list[object]) -> GeminiProvider:
    import bloom.providers.gemini as gemini_module

    monkeypatch.setattr(gemini_module.genai.types, "GenerateContentConfig", FakeGenerateContentConfig)

    provider = GeminiProvider(model="gemini-test-model")
    provider.client = FakeClient(responses)
    return provider


def test_provider_name_and_model_name(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(monkeypatch, responses=[])

    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-test-model"


def test_generate_text_returns_stripped_response_text(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[SimpleNamespace(text="  hello world  \n")],
    )

    text = provider.generate_text(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert text == "hello world"

    calls = provider.client.models.calls
    assert len(calls) == 1
    assert calls[0]["model"] == "gemini-test-model"
    assert calls[0]["contents"] == "USER"
    assert isinstance(calls[0]["config"], FakeGenerateContentConfig)
    assert calls[0]["config"].system_instruction == "SYSTEM"


def test_generate_text_raises_on_empty_response(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[SimpleNamespace(text="")],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Gemini returned an empty response."


def test_generate_text_raises_when_response_has_no_text(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[SimpleNamespace()],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Gemini returned an empty response."


def test_generate_json_returns_direct_json_when_parse_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[SimpleNamespace(text='{"summary": "ok"}')],
    )

    result = provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert result == {"summary": "ok"}

    calls = provider.client.models.calls
    assert len(calls) == 1
    assert calls[0]["contents"] == "USER"


def test_generate_json_uses_repair_prompt_when_first_parse_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            SimpleNamespace(text="not valid json"),
            SimpleNamespace(text='{"summary": "repaired"}'),
        ],
    )

    result = provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert result == {"summary": "repaired"}

    calls = provider.client.models.calls
    assert len(calls) == 2

    assert calls[0]["contents"] == "USER"
    assert calls[1]["contents"].startswith("Reformat your previous response into valid JSON only.")
    assert "Previous response:\nnot valid json" in calls[1]["contents"]


def test_generate_json_truncates_repair_prompt_previous_response_to_4000_chars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    long_text = "x" * 5000

    provider = make_provider(
        monkeypatch,
        responses=[
            SimpleNamespace(text=long_text),
            SimpleNamespace(text='{"summary": "repaired"}'),
        ],
    )

    provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

   
