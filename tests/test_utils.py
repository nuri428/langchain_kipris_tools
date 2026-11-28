"""get_response / get_nested_key_value 단위 테스트 (requests 모킹)."""
import logging

import pytest
import requests

from langchain_kipris_tools.kipris_api import utils

XML = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    "<response><header><successYN>Y</successYN></header>"
    "<body><items><item><a>1</a></item></items></body></response>"
)
URL = "http://plus.kipris.or.kr/openapi/rest/x?word=a&accessKey=SECRET"


class FakeResponse:
    def __init__(self, text="", status=200):
        self.text = text
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} error")


def patch_get(monkeypatch, result):
    def fake_get(self, url, timeout=None):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(requests.Session, "get", fake_get)


def test_get_response_parses_xml(monkeypatch):
    patch_get(monkeypatch, FakeResponse(XML))
    assert utils.get_response(URL)["response"]["body"]["items"]["item"]["a"] == "1"


@pytest.mark.parametrize(
    "error",
    [
        requests.exceptions.Timeout("t"),
        requests.exceptions.ConnectionError("c"),
        requests.exceptions.RequestException("r"),
        RuntimeError("unexpected"),
    ],
)
def test_get_response_returns_empty_on_errors(monkeypatch, error):
    patch_get(monkeypatch, error)
    assert utils.get_response(URL) == {}


def test_get_response_http_error_status(monkeypatch):
    patch_get(monkeypatch, FakeResponse("boom", status=500))
    assert utils.get_response(URL) == {}


def test_get_response_non_xml(monkeypatch):
    patch_get(monkeypatch, FakeResponse("<<not xml"))
    assert utils.get_response(URL) == {}


@pytest.mark.parametrize("result", [FakeResponse(XML), FakeResponse("x", 500), requests.exceptions.Timeout("t")])
def test_get_response_never_logs_api_key(monkeypatch, caplog, result):
    patch_get(monkeypatch, result)
    with caplog.at_level(logging.DEBUG):
        utils.get_response(URL)
    assert "SECRET" not in caplog.text


@pytest.mark.parametrize(
    "data, path, expected",
    [
        ({"a": {"b": 1}}, "a.b", 1),
        ({"a": {"b": 1}}, "a.c", "d"),
        ({"a": None}, "a", "d"),
        (None, "a", "d"),
        ({"a": [1]}, "a.b", "d"),
    ],
)
def test_get_nested_key_value(data, path, expected):
    assert utils.get_nested_key_value(data, path, default_value="d") == expected
