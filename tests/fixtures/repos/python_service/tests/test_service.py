from src.service import handle_request


def test_handle_request() -> None:
    assert handle_request({"x": 1})["ok"] is True
