from __future__ import annotations

import pytest

from bloom.providers.errors import (
    ProviderConfigError,
    ProviderRequestError,
    ProviderResponseError,
)
from bloom.providers.ollama import (
    DEFAULT_OLLAMA_BASE_URL,
    MAX_REPAIR_RESPONSE_CHARS,
)


class FakeResponseError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class FakeClient:
    def __init__(self, responses: list[object]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        format: str | None = None,
    ) -> object:
        self.calls.append(
            {
                "model": model,
                "messages": messages,
                "format": format,
            }
        )
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def make_provider(
    monkeypatch: pytest.MonkeyPatch,
    responses: list[object],
    *,
    model: str = "llama3.1",
    base_url: str | None = None,
) -> object:
    import bloom.providers.ollama as ollama_module

    provider = ollama_module.OllamaProvider.__new__(ollama_module.OllamaProvider)
    provider.model = model
    provider.base_url = (base_url or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
    provider.client = FakeClient(responses)
    provider.json_mode = ollama_module.NativeJsonMode()

    monkeypatch.setattr(ollama_module.ollama, "ResponseError", FakeResponseError)
    return provider

def test_provider_constants_are_expected() -> None:
    assert DEFAULT_OLLAMA_BASE_URL == "http://localhost:11434"
    assert MAX_REPAIR_RESPONSE_CHARS == 4000


def test_provider_name_and_model_name(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(monkeypatch, responses=[])

    assert provider.provider_name == "ollama"
    assert provider.model_name == "llama3.1"


def test_init_uses_explicit_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    import bloom.providers.ollama as ollama_module

    created: dict[str, object] = {}

    class RecordingClient:
        def __init__(self, *, host: str) -> None:
            created["host"] = host

    monkeypatch.setattr(ollama_module.ollama, "Client", RecordingClient)

    provider = ollama_module.OllamaProvider(model="llama3.1", base_url="http://localhost:11434/")

    assert provider.base_url == "http://localhost:11434"
    assert created["host"] == "http://localhost:11434"


def test_init_uses_env_base_url_when_not_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    import bloom.providers.ollama as ollama_module

    created: dict[str, object] = {}

    class RecordingClient:
        def __init__(self, *, host: str) -> None:
            created["host"] = host

    monkeypatch.setenv("BLOOM_OLLAMA_BASE_URL", "http://ollama.internal:11434/")
    monkeypatch.setattr(ollama_module.ollama, "Client", RecordingClient)

    provider = ollama_module.OllamaProvider(model="llama3.1")

    assert provider.base_url == "http://ollama.internal:11434"
    assert created["host"] == "http://ollama.internal:11434"


def test_init_uses_default_base_url_when_not_explicit_or_env(monkeypatch: pytest.MonkeyPatch) -> None:
    import bloom.providers.ollama as ollama_module

    created: dict[str, object] = {}

    class RecordingClient:
        def __init__(self, *, host: str) -> None:
            created["host"] = host

    monkeypatch.delenv("BLOOM_OLLAMA_BASE_URL", raising=False)
    monkeypatch.setattr(ollama_module.ollama, "Client", RecordingClient)

    provider = ollama_module.OllamaProvider(model="llama3.1")

    assert provider.base_url == DEFAULT_OLLAMA_BASE_URL
    assert created["host"] == DEFAULT_OLLAMA_BASE_URL


def test_generate_text_returns_stripped_message_content(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            {"message": {"content": "  hello from ollama  \n"}},
        ],
    )

    text = provider.generate_text(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert text == "hello from ollama"

    calls = provider.client.calls
    assert len(calls) == 1
    assert calls[0]["model"] == "llama3.1"
    assert calls[0]["format"] is None
    assert calls[0]["messages"] == [
        {"role": "system", "content": "SYSTEM"},
        {"role": "user", "content": "USER"},
    ]


def test_generate_text_supports_object_style_message_response(monkeypatch: pytest.MonkeyPatch) -> None:
    class MessageObj:
        def __init__(self, content: str) -> None:
            self.content = content

    class ResponseObj:
        def __init__(self, content: str) -> None:
            self.message = MessageObj(content)

    provider = make_provider(
        monkeypatch,
        responses=[ResponseObj("  object content  ")],
    )

    text = provider.generate_text(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert text == "object content"


def test_generate_text_raises_on_empty_response(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[{"message": {"content": ""}}],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Ollama returned an empty response."


def test_generate_json_returns_direct_json_when_parse_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            {"message": {"content": '{"summary": "ok"}'}},
        ],
    )

    result = provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert result == {"summary": "ok"}

    calls = provider.client.calls
    assert len(calls) == 1
    assert calls[0]["format"] == "json"


def test_generate_json_uses_repair_prompt_when_first_parse_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            {"message": {"content": "not valid json"}},
            {"message": {"content": '{"summary": "repaired"}'}},
        ],
    )

    result = provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    assert result == {"summary": "repaired"}

    calls = provider.client.calls
    assert len(calls) == 2

    assert calls[0]["format"] == "json"
    assert calls[0]["messages"][1]["content"] == "USER"

    assert calls[1]["format"] is None
    repair_prompt = calls[1]["messages"][1]["content"]
    assert repair_prompt.startswith("Reformat your previous response into valid JSON only.")
    assert "Previous response:\nnot valid json" in repair_prompt


def test_generate_json_truncates_repair_prompt_previous_response_to_constant_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    long_text = "x" * (MAX_REPAIR_RESPONSE_CHARS + 1000)

    provider = make_provider(
        monkeypatch,
        responses=[
            {"message": {"content": long_text}},
            {"message": {"content": '{"summary": "repaired"}'}},
        ],
    )

    provider.generate_json(
        system_prompt="SYSTEM",
        user_prompt="USER",
    )

    repair_prompt = provider.client.calls[1]["messages"][1]["content"]
    expected_suffix = f"Previous response:\n{'x' * MAX_REPAIR_RESPONSE_CHARS}"
    assert expected_suffix in repair_prompt
    assert f"Previous response:\n{long_text}" not in repair_prompt


def test_generate_json_raises_on_empty_json_response(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            {"message": {"content": ""}},
        ],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        provider.generate_json(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Ollama returned an empty JSON response."


def test_generate_json_raises_after_failed_repair(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[
            {"message": {"content": "not json"}},
            {"message": {"content": "still not json"}},
        ],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        provider.generate_json(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    message = str(exc_info.value)
    assert "Failed to parse Ollama JSON response after retry." in message
    assert "First response:\nnot json" in message
    assert "Retry response:\nstill not json" in message


def test_generate_text_maps_model_not_found_to_provider_request_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeResponseError("model 'llama3.1' not found", status_code=404)],
    )

    with pytest.raises(ProviderRequestError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == (
        "Ollama model 'llama3.1' was not found at http://localhost:11434."
    )


def test_generate_text_maps_endpoint_not_found_to_provider_request_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeResponseError("not found", status_code=404)],
    )

    with pytest.raises(ProviderRequestError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Ollama model 'llama3.1' was not found at http://localhost:11434."


def test_generate_text_maps_bad_request_to_provider_request_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeResponseError("bad request", status_code=400)],
    )

    with pytest.raises(ProviderRequestError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Ollama request failed: bad request"


def test_generate_text_maps_other_response_error_to_provider_request_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[FakeResponseError("server exploded", status_code=500)],
    )

    with pytest.raises(ProviderRequestError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    assert str(exc_info.value) == "Ollama request failed: server exploded"


def test_generate_text_maps_connection_failure_to_provider_config_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = make_provider(
        monkeypatch,
        responses=[RuntimeError("connection refused")],
    )

    with pytest.raises(ProviderConfigError) as exc_info:
        provider.generate_text(
            system_prompt="SYSTEM",
            user_prompt="USER",
        )

    message = str(exc_info.value)
    assert "Could not connect to Ollama at http://localhost:11434." in message
    assert "Make sure the Ollama server is running and reachable." in message
