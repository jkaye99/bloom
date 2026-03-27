from src.serve.handler import handle_request


def test_handle_request() -> None:
    assert handle_request({"ok": "true"}) is True
