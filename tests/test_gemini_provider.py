from __future__ import annotations

import pytest

from bloom.providers.errors import (
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
)


class _FakeConfig:
    def __init__(self, *, system_instruction: str) -> None:
        self.system_instruction = system_instruction


class _FakeTypes:
    GenerateContentConfig = _FakeConfig


class _FakeModels:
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
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class _FakeClient:
    def __init__(self, responses: list[object]) -> None:
        self.models = _FakeModels(responses)


class _FakeResponse:
    def __init__(self, text):
        self.text = text


def _make_provider(
    monkeypatch: pytest.MonkeyPatch,
    *,
    model: str = "gemini-3.1-flash-lite-preview",
    responses: list[object],
) -> object:
    import bloom.providers.gemini as gemini_module

    provider = gemini_module.GeminiProvider.__new__(gemini_module.GeminiProvider)
    provider.model = model
    provider.client = _FakeClient(responses)
    provider.json_mode = gemini_module.PromptOnlyJsonMode()

    monkeypatch.setattr(gemini_module, "genai", type("FakeGenAI", (), {"types": _FakeTypes})())

    return provider


def test_provider_name_and_model_name(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _make_provider(
        monkeypatch,
        model="gemini-2.5-flash",
        responses=[],
    )

    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-2.5-flash"


def test_generate_text_returns_stripped_response_text(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[_FakeResponse("  hello world  ")],
    )

    result = provider.generate_text(
        system_prompt="system prompt",
        user_prompt="user prompt",
    )

    assert result == "hello world"
    assert len(provider.client.models.calls) == 1

    call = provider.client.models.calls[0]
    assert call["model"] == "gemini-3.1-flash-lite-preview"
    assert call["contents"] == "user prompt"
    assert call["config"].system_instruction == "system prompt"


def test_generate_text_raises_on_empty_response(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[_FakeResponse("")],
    )

    with pytest.raises(ProviderResponseError, match="empty response"):
        provider.generate_text(
            system_prompt="system prompt",
            user_prompt="user prompt",
        )


def test_generate_text_raises_when_response_has_no_text(monkeypatch: pytest.MonkeyPatch) -> None:
    class _NoTextResponse:
        pass

    provider = _make_provider(
        monkeypatch,
        responses=[_NoTextResponse()],
    )

    with pytest.raises(ProviderResponseError, match="empty response"):
        provider.generate_text(
            system_prompt="system prompt",
            user_prompt="user prompt",
        )


def test_generate_json_returns_direct_json_when_parse_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[_FakeResponse('{"ok": true, "value": 3}')],
    )

    result = provider.generate_json(
        system_prompt="system prompt",
        user_prompt="user prompt",
    )

    assert result == {"ok": True, "value": 3}
    assert len(provider.client.models.calls) == 1


def test_generate_json_uses_repair_prompt_when_first_parse_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[
            _FakeResponse("not json"),
            _FakeResponse('{"fixed": true}'),
        ],
    )

    result = provider.generate_json(
        system_prompt="system prompt",
        user_prompt="user prompt",
    )

    assert result == {"fixed": True}
    assert len(provider.client.models.calls) == 2

    first_call = provider.client.models.calls[0]
    second_call = provider.client.models.calls[1]

    assert first_call["contents"] == "user prompt"
    assert second_call["config"].system_instruction == "system prompt"
    assert "Reformat your previous response into valid JSON only." in second_call["contents"]
    assert "Previous response:\nnot json" in second_call["contents"]


def test_generate_json_truncates_repair_prompt_previous_response_to_4000_chars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    long_bad_response = "x" * 5000

    provider = _make_provider(
        monkeypatch,
        responses=[
            _FakeResponse(long_bad_response),
            _FakeResponse('{"fixed": true}'),
        ],
    )

    result = provider.generate_json(
        system_prompt="system prompt",
        user_prompt="user prompt",
    )

    assert result == {"fixed": True}
    assert len(provider.client.models.calls) == 2

    repair_prompt = provider.client.models.calls[1]["contents"]

    assert "Previous response:\n" in repair_prompt
    assert ("x" * 4000) in repair_prompt
    assert ("x" * 4001) not in repair_prompt


def test_generate_json_raises_when_repair_also_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[
            _FakeResponse("not json"),
            _FakeResponse("still not json"),
        ],
    )

    with pytest.raises(ProviderResponseError, match="Failed to parse Gemini JSON response after retry"):
        provider.generate_json(
            system_prompt="system prompt",
            user_prompt="user prompt",
        )


class _FakeAuthError(Exception):
    pass


class _FakeRateLimitError(Exception):
    pass


class _FakeInvalidArgumentError(Exception):
    pass


class _FakeConnectionError(ConnectionError):
    pass


def test_generate_text_maps_auth_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[_FakeAuthError("bad api key")],
    )

    with pytest.raises(ProviderConfigError, match="Authentication failed"):
        provider.generate_text(system_prompt="system prompt", user_prompt="user prompt")


def test_generate_text_maps_rate_limit_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[_FakeRateLimitError("quota exceeded")],
    )

    with pytest.raises(ProviderRateLimitError, match="quota exceeded"):
        provider.generate_text(system_prompt="system prompt", user_prompt="user prompt")


def test_generate_text_maps_invalid_argument_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[_FakeInvalidArgumentError("bad request")],
    )

    with pytest.raises(ProviderRequestError, match="Gemini request failed: bad request"):
        provider.generate_text(system_prompt="system prompt", user_prompt="user prompt")


def test_generate_text_maps_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _make_provider(
        monkeypatch,
        responses=[_FakeConnectionError("network down")],
    )

    with pytest.raises(ProviderConfigError, match="Could not connect to Gemini"):
        provider.generate_text(system_prompt="system prompt", user_prompt="user prompt")
