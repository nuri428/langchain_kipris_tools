"""최종 재리뷰 지적(2, 3, 5, 6번) 회귀 테스트."""
import logging

import pytest
import requests

from langchain_kipris_tools import (
    ForeignPatentApplicantSearchTool,
    ForeignPatentApplicationNumberSearchTool,
    ForeignPatentFreeSearchTool,
    ForeignPatentInternationalApplicationNumberSearchTool,
    ForeignPatentInternationalOpenNumberSearchTool,
    KoreanPatentApplicantSearchTool,
    KoreanPatentApplicationNumberSearchTool,
    KoreanPatentDetailSearchTool,
    KoreanPatentKeywordSearchTool,
    KoreanPatentRighterSearchTool,
    KoreanPatentSearchTool,
    KoreanPatentSummarySearchTool,
)
from langchain_kipris_tools.kipris_api import abs_class, utils
from langchain_kipris_tools.kipris_api.utils import KiprisAPIError
from langchain_kipris_tools.kipris_tools.validators import normalize_application_number

URL = "http://plus.kipris.or.kr/p?word=a&accessKey=SECRET+KEY/abc=="


class Resp:
    def __init__(self, text):
        self.text, self.status_code = text, 200

    def raise_for_status(self):
        return None


def patch_get(monkeypatch, text):
    monkeypatch.setattr(requests.Session, "get", lambda self, url, timeout=None: Resp(text))


# ---- 2. response 가 루트가 아닌 정상 XML 은 "결과 0건"이 아니라 오류 ----
@pytest.mark.parametrize(
    "xml",
    [
        '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><body>점검 중입니다</body></html>',
        "<error><code>500</code></error>",
        "<OpenAPI_ServiceResponse/>",
        "<OpenAPI_ServiceResponse></OpenAPI_ServiceResponse>",
    ],
)
def test_non_response_root_is_an_error(monkeypatch, xml):
    patch_get(monkeypatch, xml)
    with pytest.raises(KiprisAPIError):
        utils.get_response(URL)


def test_response_root_variants_are_still_success(monkeypatch):
    for xml in (
        "<response><header><resultCode>00</resultCode></header><body><items/></body></response>",
        "<response><body><items/></body></response>",  # 헤더 없음
        "<response><header/></response>",  # 빈 헤더
    ):
        patch_get(monkeypatch, xml)
        assert "response" in utils.get_response(URL)


def test_server_messages_are_masked(monkeypatch):
    # 서버가 요청 URL 을 메시지에 되돌려 주는 경우에도 API 키가 오류 메시지에 남지 않는다.
    echo = "<response><header><resultCode>30</resultCode><resultMsg>bad request " + URL.replace("&", "&amp;") + "</resultMsg></header></response>"
    patch_get(monkeypatch, echo)
    with pytest.raises(KiprisAPIError) as exc:
        utils.get_response(URL)
    assert "SECRET" not in str(exc.value) and "accessKey=***" in str(exc.value)
    gateway = "<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>x accessKey=SECRET+KEY/abc== y</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"
    patch_get(monkeypatch, gateway)
    with pytest.raises(KiprisAPIError) as exc:
        utils.get_response(URL)
    assert "SECRET" not in str(exc.value)


def test_default_timeout_is_defined_once():
    import inspect

    assert inspect.getsource(utils).count("DEFAULT_TIMEOUT = ") == 1


# ---- 3. 전각/비ASCII 숫자는 출원번호가 아니다 ----
@pytest.mark.parametrize("bad", ["１０２０２５００１０４９１", "١٠٢٠٢٥٠٠١٠٤٩١", "1020250010491a", "10 2025 001049"])
def test_non_ascii_digits_are_rejected(bad):
    with pytest.raises(ValueError, match="13 digits"):
        normalize_application_number(bad)


@pytest.mark.parametrize("good", ["1020250010491", "10-2025-0010491", " 1020250010491 ", "20-2020-0001234"])
def test_valid_application_numbers_still_pass(good):
    assert len(normalize_application_number(good)) == 13


# ---- 5. 모든 도구가 알 수 없는 필드를 조용히 버리지 않는다 ----
ALL_TOOLS_AND_ARGS = [
    (KoreanPatentKeywordSearchTool, {"word": "x"}),
    (KoreanPatentSearchTool, {"word": "x"}),
    (KoreanPatentApplicantSearchTool, {"applicant": "삼성"}),
    (KoreanPatentRighterSearchTool, {"righter": "삼성"}),
    (KoreanPatentApplicationNumberSearchTool, {"application_number": "1020250010491"}),
    (KoreanPatentSummarySearchTool, {"application_number": "1020250010491"}),
    (KoreanPatentDetailSearchTool, {"application_number": "1020250010491"}),
    (ForeignPatentFreeSearchTool, {"free": "x"}),
    (ForeignPatentApplicantSearchTool, {"applicant": "x"}),
    (ForeignPatentApplicationNumberSearchTool, {"application_number": "06614438"}),
    (ForeignPatentInternationalApplicationNumberSearchTool, {"international_application_number": "PCT/KR2020/001234"}),
    (ForeignPatentInternationalOpenNumberSearchTool, {"international_open_number": "WO2020123456"}),
]


@pytest.mark.parametrize("tool_cls, args", ALL_TOOLS_AND_ARGS, ids=[c.__name__ for c, _ in ALL_TOOLS_AND_ARGS])
def test_every_tool_rejects_unknown_fields(monkeypatch, tool_cls, args):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    calls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: calls.append(url) or {"response": {"body": {"items": {}}}})
    tool = tool_cls()
    msg = tool.invoke({"name": tool.name, "args": {**args, "bogus_field": "x"}, "id": "1", "type": "tool_call"})
    assert msg.status == "error" and "bogus_field" in msg.content and calls == []
    # 같은 인자에서 알 수 없는 필드만 빼면 정상 호출된다 (검증이 정상 입력을 막지 않는다)
    ok = tool.invoke({"name": tool.name, "args": args, "id": "2", "type": "tool_call"})
    assert ok.status != "error" and len(calls) == 1


def test_valid_calls_with_null_optionals_still_work(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: {"response": {"body": {"items": {}}}})
    tool = ForeignPatentFreeSearchTool()
    msg = tool.invoke({"name": tool.name, "args": {"free": "x", "current_page": None, "sort_state": None}, "id": "1", "type": "tool_call"})
    assert msg.status != "error"


def test_logging_does_not_leak_key_on_gateway_error(monkeypatch, caplog):
    patch_get(monkeypatch, "<OpenAPI_ServiceResponse/>")
    with caplog.at_level(logging.DEBUG), pytest.raises(KiprisAPIError):
        utils.get_response(URL)
    assert "SECRET" not in caplog.text
