from __future__ import annotations

import pytest

from bloom.settings import load_settings


@pytest.fixture(autouse=True)
def clear_bloom_settings_cache():
    load_settings.cache_clear()
    try:
        yield
    finally:
        load_settings.cache_clear()
