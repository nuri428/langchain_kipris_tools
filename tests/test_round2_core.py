"""재리뷰 2회차(10~12번): 게이트웨이 오류 응답, 예외 컨텍스트 키 노출, 해외 도구 입력 검증."""
import traceback
import typing as t

import pytest
import requests

from langchain_kipris_tools import ForeignPatentFreeSearchTool
from langchain_kipris_tools.kipris_api import abs_class, utils
from langchain_kipris_tools.kipris_api.foreign.code import CollectionValues, SortField, count_dict, sort_field_dict
from langchain_kipris_tools.kipris_api.utils import KiprisAPIError

URL = "http://plus.kipris.or.kr/p?word=a&accessKey=SECRET+KEY/abc=="


class Resp:
    def __init__(self, text="", status=200):
        self.text, self.status_code = text, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} for url: {URL}")


def patch_get(monkeypatch, outcome):
    def fake(self, url, timeout=None):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(requests.Session, "get", fake)


# ---- 10. response.header 없는 게이트웨이 오류 형식도 "결과 0건"이 아니라 오류 ----
GATEWAY_ERROR = (
    '<?xml version="1.0" encoding="UTF-8"?><OpenAPI_ServiceResponse><cmmMsgHeader>'
    "<errMsg>SERVICE ERROR</errMsg><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg>"
    "<returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"
)


def test_gateway_error_format_raises(monkeypatch):
    patch_get(monkeypatch, Resp(GATEWAY_ERROR))
    with pytest.raises(KiprisAPIError, match=r"gateway error \[30\] SERVICE_KEY_IS_NOT_REGISTERED_ERROR"):
        utils.get_response(URL)


def test_gateway_error_through_search_api_is_not_empty_result(monkeypatch):
    from langchain_kipris_tools.kipris_api.korean import PatentFreeSearchAPI

    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    patch_get(monkeypatch, Resp(GATEWAY_ERROR))
    with pytest.raises(KiprisAPIError):
        PatentFreeSearchAPI().search("이차전지")


def test_valid_empty_body_is_still_success(monkeypatch):
    xml = '<?xml version="1.0"?><response><header><resultCode>00</resultCode></header><body><items/></body></response>'
    patch_get(monkeypatch, Resp(xml))
    assert utils.get_response(URL)["response"]["header"]["resultCode"] == "00"


# ---- 11. 원본 requests 예외(전체 URL=API 키 포함)가 __context__ 로 남지 않는다 ----
@pytest.mark.parametrize(
    "outcome",
    [
        Resp(status=500),
        requests.exceptions.ConnectionError(f"refused for url: {URL}"),
        requests.exceptions.Timeout(f"timed out {URL}"),
        RuntimeError(f"unexpected {URL}"),
        Resp("<<not xml"),
    ],
)
def test_no_exception_context_chain_leaks_url(monkeypatch, outcome):
    patch_get(monkeypatch, outcome)
    with pytest.raises(KiprisAPIError) as exc:
        utils.get_response(URL)
    assert exc.value.__context__ is None and exc.value.__cause__ is None
    rendered = "".join(traceback.format_exception(exc.value))
    assert "SECRET" not in rendered and "abc==" not in rendered


# ---- 12. 해외 도구: 페이지와 코드값 검증 ----
def test_foreign_literals_match_code_tables():
    assert set(t.get_args(CollectionValues)) == set(count_dict)
    assert set(t.get_args(SortField)) == set(sort_field_dict)


@pytest.mark.parametrize(
    "args, field",
    [
        ({"free": "x", "current_page": 0}, "current_page"),
        ({"free": "x", "current_page": -3}, "current_page"),
        ({"free": "x", "sort_field": "ZZ"}, "sort_field"),
        ({"free": "x", "collection_values": "XX"}, "collection_values"),
        ({"free": "x", "collection_values": "US,EP"}, "collection_values"),  # 다중 국가 선택 불가
    ],
)
def test_foreign_tool_rejects_bad_input_before_calling_server(monkeypatch, args, field):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    calls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: calls.append(url) or {})
    tool = ForeignPatentFreeSearchTool()
    msg = tool.invoke({"name": tool.name, "args": args, "id": "1", "type": "tool_call"})
    assert msg.status == "error" and field in msg.content and calls == []


def test_foreign_tool_still_accepts_valid_and_none_values(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    urls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: urls.append(url) or {})
    ForeignPatentFreeSearchTool().run({"free": "x", "current_page": None, "sort_field": "FD", "collection_values": "JP"})
    assert "currentPage=1" in urls[0] and "sortField=FD" in urls[0] and "collectionValues=JP" in urls[0]
