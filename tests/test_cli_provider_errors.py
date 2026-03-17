from __future__ import annotations

import pytest

from bloom import cli
from bloom.providers.errors import ProviderConfigError, ProviderRequestError


def test_cli_surfaces_provider_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run_review_job(**_: object) -> object:
        raise ProviderConfigError("Unsupported provider: gemnii")

    monkeypatch.setattr(cli, "run_review_job", fake_run_review_job)

    with pytest.raises(SystemExit) as exc_info:
        cli.main([])

    assert str(exc_info.value) == "Provider error: Unsupported provider: gemnii"


def test_cli_surfaces_provider_request_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run_review_job(**_: object) -> object:
        raise ProviderRequestError("OllamaProvider is not implemented yet.")

    monkeypatch.setattr(cli, "run_review_job", fake_run_review_job)

    with pytest.raises(SystemExit) as exc_info:
        cli.main([])

    assert str(exc_info.value) == "Provider error: OllamaProvider is not implemented yet."
