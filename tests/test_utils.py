"""get_response / get_nested_key_value 단위 테스트 (requests 모킹)."""
import logging

import pytest
import requests

from langchain_kipris_tools.kipris_api import utils
from langchain_kipris_tools.kipris_api.utils import KiprisAPIError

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
def test_get_response_raises_kipris_error_on_failures(monkeypatch, error):
    patch_get(monkeypatch, error)
    with pytest.raises(KiprisAPIError) as exc:
        utils.get_response(URL)
    assert "SECRET" not in str(exc.value)
    assert exc.value.__cause__ is None  # 원인 예외(URL/키 포함)를 연쇄하지 않는다


def test_get_response_http_error_status(monkeypatch):
    patch_get(monkeypatch, FakeResponse("boom", status=500))
    with pytest.raises(KiprisAPIError):
        utils.get_response(URL)


def test_get_response_non_xml(monkeypatch):
    patch_get(monkeypatch, FakeResponse("<<not xml"))
    with pytest.raises(KiprisAPIError):
        utils.get_response(URL)


@pytest.mark.parametrize("result", [FakeResponse(XML), FakeResponse("x", 500), requests.exceptions.Timeout("t")])
def test_get_response_never_logs_api_key(monkeypatch, caplog, result):
    patch_get(monkeypatch, result)
    with caplog.at_level(logging.DEBUG):
        try:
            utils.get_response(URL)
        except KiprisAPIError:
            pass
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


def test_service_failure_header_raises_but_empty_result_does_not(monkeypatch):
    failed = XML.replace("<successYN>Y</successYN>", "<successYN>N</successYN><resultCode>30</resultCode><resultMsg>SERVICE KEY IS NOT REGISTERED</resultMsg>")
    patch_get(monkeypatch, FakeResponse(failed))
    with pytest.raises(KiprisAPIError, match="SERVICE KEY IS NOT REGISTERED"):
        utils.get_response(URL)

    empty = '<?xml version="1.0"?><response><header><successYN>Y</successYN></header><body><items/></body></response>'
    patch_get(monkeypatch, FakeResponse(empty))
    assert utils.get_response(URL)["response"]["header"]["successYN"] == "Y"  # 결과 없음은 오류가 아니다


def test_timeout_is_configurable(monkeypatch):
    seen = {}

    def fake_get(self, url, timeout=None):
        seen["timeout"] = timeout
        return FakeResponse(XML)

    monkeypatch.setattr(requests.Session, "get", fake_get)
    utils.get_response(URL)
    assert seen["timeout"] == utils.DEFAULT_TIMEOUT == 30
    utils.get_response(URL, timeout=5)
    assert seen["timeout"] == 5


@pytest.mark.parametrize(
    "header, expect_error",
    [
        ("<resultCode>00</resultCode><resultMsg>success</resultMsg>", False),  # 실서버: 정상(0건 포함)
        ("<resultCode>30</resultCode><resultMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</resultMsg>", True),  # 키 오류
        ("<resultCode>11</resultCode><resultMsg>No Mandatory Request Parameters Error</resultMsg>", True),
        ("<resultCode>10</resultCode><resultMsg>INVALID_REQUEST_PARAMETER_ERROR</resultMsg>", True),
        ("<successYN>N</successYN><resultCode>30</resultCode><resultMsg>X</resultMsg>", True),  # kipo-api 계열
        ("<successYN>Y</successYN><resultCode>00</resultCode>", False),
        ("", False),  # 헤더에 코드가 없으면 판단하지 않는다
    ],
)
def test_result_code_header_classification(monkeypatch, header, expect_error):
    xml = f'<?xml version="1.0"?><response><header>{header}</header><body><items/></body></response>'
    patch_get(monkeypatch, FakeResponse(xml))
    if expect_error:
        with pytest.raises(KiprisAPIError, match=r"\[\d+\]"):
            utils.get_response(URL)
    else:
        assert "response" in utils.get_response(URL)


def test_urllib3_debug_log_masks_api_key(caplog):
    # requests/urllib3 는 DEBUG 레벨에서 요청 URL 전체를 기록한다. (키는 URL 인코딩된 형태로 들어 있다)
    import logging as _logging

    with caplog.at_level(_logging.DEBUG):
        _logging.getLogger("urllib3.connectionpool").debug(
            '%s "%s %s HTTP/1.1" %s', "http://plus.kipris.or.kr:80", "GET", "/p?word=a&ServiceKey=SECRET%3D%2B&x=1", 200
        )
    assert "SECRET" not in caplog.text and "ServiceKey=***&x=1" in caplog.text
