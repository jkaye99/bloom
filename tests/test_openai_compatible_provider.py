from __future__ import annotations

import pytest

from bloom.providers.config import NativeJsonMode
from bloom.providers.errors import (
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
)
from bloom.providers.openai_compatible import (
    DEFAULT_OPENAI_COMPATIBLE_BASE_URL,
    MAX_REPAIR_RESPONSE_CHARS,
    OpenAICompatibleProvider,
)


class FakeRateLimitError(Exception):
    pass


class FakeAPIConnectionError(Exception):
    pass


class FakeAPIStatusError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = FakeMessage(content)


class FakeResponseObject:
    def __init__(self, content: str) -> None:
        self.choices = [FakeChoice(content)]


class FakeCompletionsAPI:
    def __init__(self, responses: list[object]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    def create(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        response_format: dict[str, str] | None = None,
    ) -> object:
        self.calls.append(
            {
                "model": model,
                "messages": messages,
                "response_format": response_format,
            }
        )
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class FakeChatAPI:
    def __init__(self, responses: list[object]) -> None:
        self.completions = FakeCompletionsAPI(responses)


class FakeClient:
    def __init__(self, responses: list[object]) -> None:
        self.chat = FakeChatAPI(responses)


class RecordingOpenAI:
    def __init__(self, *, api_key: str | None = None, base_url: str | None = None) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.chat = FakeChatAPI([])


def make_provider(
    monkeypatch: pytest.MonkeyPatch,
    responses: list[object],
    *,
    model: str = "gpt-test",
    api_key: str | None = "test-key",
    base_url: str | None = None,
) -> OpenAICompatibleProvider:
    import bloom.providers.openai_compatible as module

    monkeypatch.setattr(module.openai, "RateLimitError", FakeRateLimitError)
    monkeypatch.setattr(module.openai, "APIConnectionError", FakeAPIConnectionError)
    monkeypatch.setattr(module.openai, "APIStatusError", FakeAPIStatusError)
    monkeypatch.setattr(module, "OpenAI", RecordingOpenAI)

    provider = OpenAICompatibleProvider(
        model=model,
        api_key=api_key,
        base_url=base_url,
    )
    provider.client = FakeClient(responses)
    return provider


def test_provider_constants_are_expected() -> None:
    assert DEFAULT_OPENAI_COMPATIBLE_BASE_URL == "https://api.openai.com/v1"
    assert MAX_REPAIR_RESPONSE_CHARS == 4000


def test_provider_name_and_model_name(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(monkeypatch, responses=[])

    assert provider.provider_name == "openai_compatible"
    assert provider.model_name == "gpt-test"


def test_init_uses_explicit_base_url_and_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    import bloom.providers.openai_compatible as module

    created: dict[str, object] = {}

    class RecordingClient:
        def __init__(self, *, api_key: str | None = None, base_url: str | None = None) -> None:
            created["api_key"] = api_key
            created["base_url"] = base_url

    monkeypatch.setattr(module, "OpenAI", RecordingClient)

    provider = OpenAICompatibleProvider(
        model="gpt-test",
        api_key="abc123",
        base_url="https://example.test/api/",
    )

    assert provider.base_url == "https://example.test/api"
    assert created["api_key"] == "abc123"
    assert created["base_url"] == "https://example.test/api"


def test_init_uses_env_values_when_not_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    import bloom.providers.openai_compatible as module

    created: dict[str, object] = {}

    class RecordingClient:
        def __init__(self, *, api_key: str | None = None, base_url: str | None = None) -> None:
            created["api_key"] = api_key
            created["base_url"] = base_url

    monkeypatch.setenv("BLOOM_OPENAI_API_KEY", "env-key")
    monkeypatch.setenv("BLOOM_OPENAI_BASE_URL", "https://openwebui.example/api/")
    monkeypatch.setattr(module, "OpenAI", RecordingClient)

    provider = OpenAICompatibleProvider(model="gpt-test")

    assert provider.base_url == "https://openwebui.example/api"
    assert created["api_key"] == "env-key"
    assert created["base_url"] == "https://openwebui.example/api"


def test_init_uses_default_base_url_when_not_explicit_or_env(monkeypatch: pytest.MonkeyPatch) -> None:
    import bloom.providers.openai_compatible as module

    created: dict[str, object] = {}

    class RecordingClient:
        def __init__(self, *, api_key: str | None = None, base_url: str | None = None) -> None:
            created["api_key"] = api_key
            created["base_url"] = base_url

    monkeypatch.delenv("BLOOM_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("BLOOM_OPENAI_BASE_URL", raising=False)
    monkeypatch.setattr(module, "OpenAI", RecordingClient)

    provider = OpenAICompatibleProvider(model="gpt-test", api_key=None, base_url=None)

    assert provider.base_url == DEFAULT_OPENAI_COMPATIBLE_BASE_URL
    assert created["api_key"] is None
    assert created["base_url"] == DEFAULT_OPENAI_COMPATIBLE_BASE_URL


def test_generate_text_returns_stripped_text_from_object_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeResponseObject("  hello world  \n")],
    )

    text = provider.generate_text(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert text == "hello world"

    calls = provider.client.chat.completions.calls
    assert len(calls) == 1
    assert calls[0]["model"] == "gpt-test"
    assert calls[0]["messages"] == [
        {"role": "system", "content": "SYSTEM"},
        {"role": "user", "content": "USER"},
    ]


def test_generate_text_supports_dict_style_response(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            {
                "choices": [
                    {
                        "message": {
                            "content": "  dict content  ",
                        }
                    }
                ]
            }
        ],
    )

    text = provider.generate_text(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert text == "dict content"


def test_generate_text_raises_on_empty_response(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[{"choices": [{"message": {"content": ""}}]}],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Provider returned an empty response."


def test_generate_json_returns_direct_json_when_parse_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeResponseObject('{"summary": "ok"}')],
    )

    result = provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert result == {"summary": "ok"}

    calls = provider.client.chat.completions.calls
    assert len(calls) == 1
    assert calls[0]["messages"][1]["content"] == "USER"


def test_generate_json_uses_repair_prompt_when_first_parse_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            FakeResponseObject("not valid json"),
            FakeResponseObject('{"summary": "repaired"}'),
        ],
    )

    result = provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert result == {"summary": "repaired"}

    calls = provider.client.chat.completions.calls
    assert len(calls) == 2
    assert calls[0]["messages"][1]["content"] == "USER"

    repair_prompt = calls[1]["messages"][1]["content"]
    assert repair_prompt.startswith("Reformat your previous response into valid JSON only.")
    assert "Previous response:\nnot valid json" in repair_prompt


def test_generate_json_truncates_repair_prompt_to_constant_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    long_text = "x" * (MAX_REPAIR_RESPONSE_CHARS + 1000)

    provider = make_provider(
        monkeypatch,
        responses=[
            FakeResponseObject(long_text),
            FakeResponseObject('{"summary": "repaired"}'),
        ],
    )

    provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    repair_prompt = provider.client.chat.completions.calls[1]["messages"][1]["content"]
    expected = f"Previous response:\n{'x' * MAX_REPAIR_RESPONSE_CHARS}"

    assert expected in repair_prompt
    assert f"Previous response:\n{long_text}" not in repair_prompt


def test_generate_json_raises_after_failed_repair(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            FakeResponseObject("not json"),
            FakeResponseObject("still not json"),
        ],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        provider.generate_json(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    message = str(exc_info.value)
    assert "Failed to parse JSON response after retry." in message
    assert "First response:\nnot json" in message
    assert "Retry response:\nstill not json" in message


def test_generate_text_maps_rate_limit_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeRateLimitError("slow down")],
    )

    with pytest.raises(ProviderRateLimitError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "slow down"


def test_generate_text_maps_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeAPIConnectionError("connection failed")],
        base_url="https://openwebui.example/api",
    )

    with pytest.raises(ProviderConfigError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == (
        "Could not connect to https://openwebui.example/api. "
        "Check the base URL, API key, and network access."
    )


def test_generate_text_maps_401_status_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeAPIStatusError("unauthorized", status_code=401)],
    )

    with pytest.raises(ProviderConfigError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Authentication failed for the OpenAI-compatible provider."


def test_generate_text_maps_404_status_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeAPIStatusError("not found", status_code=404)],
    )

    with pytest.raises(ProviderConfigError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "The OpenAI-compatible endpoint or model was not found."


def test_generate_text_maps_400_status_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeAPIStatusError("bad request", status_code=400)],
    )

    with pytest.raises(ProviderRequestError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Provider rejected the request: bad request"


def test_generate_text_maps_other_status_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeAPIStatusError("server blew up", status_code=500)],
    )

    with pytest.raises(ProviderRequestError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Provider request failed: server blew up"


def test_generate_text_maps_unexpected_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[RuntimeError("weird failure")],
    )

    with pytest.raises(ProviderRequestError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Provider request failed: weird failure"


def test_generate_json_uses_native_response_format_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeResponseObject('{"summary": "ok"}')],
    )
    provider.json_mode = NativeJsonMode()

    result = provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert result == {"summary": "ok"}
    calls = provider.client.chat.completions.calls
    assert calls[0]["response_format"] == {"type": "json_object"}
