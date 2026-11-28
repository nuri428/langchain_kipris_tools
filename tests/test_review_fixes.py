"""Fable 코드 리뷰 지적 사항(키 유출, DataFrame 잘림, Optional None, Redis 키 이스케이프) 회귀 테스트."""
import inspect
import json
import logging

import pandas as pd
import pytest
import requests

from langchain_kipris_tools import (
    ForeignPatentApplicantSearchTool,
    ForeignPatentFreeSearchTool,
    KoreanPatentDetailSearchTool,
    KoreanPatentKeywordSearchTool,
    KoreanPatentSearchTool,
    KoreanPatentSummarySearchTool,
)
from langchain_kipris_tools.kipris_api import abs_class, utils

SECRET = "SECRET+KEY/abc=="
URL = f"http://plus.kipris.or.kr/p?word=a&accessKey={SECRET}"


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")


# ---- 1. 예외 메시지로 API 키가 새지 않는다 ----
class _Resp:
    text = ""
    status_code = 500

    def raise_for_status(self):
        # requests는 예외 메시지에 전체 URL을 담는다.
        raise requests.exceptions.HTTPError(f"500 Server Error: Internal for url: {URL}")


@pytest.mark.parametrize(
    "outcome",
    [
        _Resp(),
        requests.exceptions.ConnectionError(f"Max retries exceeded with url: {URL} (Caused by X)"),
        requests.exceptions.Timeout(f"timed out for {URL}"),
        requests.exceptions.RequestException(f"failed {URL}"),
        RuntimeError(f"unexpected {URL}"),
    ],
)
def test_exception_logs_never_contain_api_key(monkeypatch, caplog, outcome):
    def fake_get(self, url, timeout=None):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(requests.Session, "get", fake_get)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(utils.KiprisAPIError) as exc:
            utils.get_response(URL)
    assert "SECRET" not in caplog.text and "abc==" not in caplog.text
    assert "SECRET" not in str(exc.value) and exc.value.__cause__ is None


def test_mask_api_key_keeps_surrounding_text():
    masked = utils.mask_api_key(f"error for url: {URL} (Caused by X)")
    assert masked == "error for url: http://plus.kipris.or.kr/p?word=a&accessKey=*** (Caused by X)"
    assert abs_class.mask_api_key is utils.mask_api_key  # 기존 import 경로 호환


# ---- 2. LLM에 전달되는 도구 출력이 잘리지 않는다 ----
def _tool_call(name, args):
    return {"name": name, "args": args, "id": "call-1", "type": "tool_call"}


def test_tool_message_content_is_complete_json_and_artifact_is_json_records(monkeypatch):
    rows = [
        {
            "ApplicationNumber": f"10{i:011d}",
            "InventionName": f"발명 {i}",
            "Abstract": "긴 개요 " * 30,
            "Applicant": "삼성",
            "ApplicationDate": "20250101",
            "InternationalpatentclassificationNumber": "H01M",
            "RegistrationStatus": "공개",
        }
        for i in range(70)
    ]
    monkeypatch.setattr(
        abs_class, "get_response", lambda url: {"response": {"body": {"items": {"PatentUtilityInfo": rows}}}}
    )
    tool = KoreanPatentKeywordSearchTool()
    msg = tool.invoke(_tool_call(tool.name, {"word": "배터리"}))
    content = json.loads(msg.content)
    assert len(content) == 70  # 중간 행 생략 없음
    assert set(content[0]) >= {"출원번호", "발명의 제목", "발명의 개요"}  # 컬럼 생략 없음
    assert "..." not in msg.content
    assert msg.artifact == content  # artifact는 content와 같은 직렬화 가능한 JSON 값이다
    assert len(pd.DataFrame(msg.artifact)) == 70  # DataFrame이 필요하면 변환한다


def test_detail_tool_returns_json_and_dict_artifact(monkeypatch):
    monkeypatch.setattr(
        abs_class, "get_response", lambda url: {"response": {"body": {"item": {"title": "한글"}}}}
    )
    tool = KoreanPatentDetailSearchTool()
    msg = tool.invoke(_tool_call(tool.name, {"application_number": "1020250010491"}))
    assert json.loads(msg.content) == {"title": "한글"} and msg.artifact == {"title": "한글"}


# ---- 3. Optional None / _run 기본값 ----
def test_none_optional_values_are_not_sent_as_none_string(monkeypatch):
    urls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url: urls.append(url) or {})
    ForeignPatentFreeSearchTool().run(
        {"free": "a b", "current_page": None, "sort_field": None, "sort_state": None, "collection_values": None}
    )
    url = urls[-1]
    assert "None" not in url
    assert "currentPage=1" in url and "sortField=AD" in url and "sortState=true" in url
    assert "collectionValues=US" in url

    KoreanPatentSearchTool().run({"word": "배터리", "lastvalue": None})
    assert "None" not in urls[-1] and "lastvalue" not in urls[-1]


@pytest.mark.parametrize(
    "tool_cls",
    [
        KoreanPatentKeywordSearchTool,
        KoreanPatentSearchTool,
        KoreanPatentDetailSearchTool,
        KoreanPatentSummarySearchTool,
        ForeignPatentFreeSearchTool,
        ForeignPatentApplicantSearchTool,
    ],
)
def test_run_arguments_have_defaults_matching_schema(tool_cls):
    params = [p for n, p in inspect.signature(tool_cls._run).parameters.items() if n not in ("self", "kwargs")]
    assert all(p.default is not inspect.Parameter.empty for p in params)


def test_patent_search_without_word_when_other_field_given(monkeypatch):
    monkeypatch.setattr(abs_class, "get_response", lambda url: {})
    content, artifact = KoreanPatentSearchTool()._run(applicant="삼성")
    assert content == "[]" and artifact == []


# ---- 4. Redis 키 이스케이프 ----


# ---- API 오류가 에이전트를 죽이지 않고 LLM에 전달된다 ----
def test_tool_turns_api_error_into_message(monkeypatch):
    def boom(self, url, timeout=None):
        raise requests.exceptions.ConnectionError(f"refused for url: {URL}")

    monkeypatch.setattr(requests.Session, "get", boom)
    tool = KoreanPatentKeywordSearchTool()
    msg = tool.invoke(_tool_call(tool.name, {"word": "배터리"}))
    assert "ConnectionError" in msg.content and "SECRET" not in msg.content


# ---- 입력 검증 ----
@pytest.mark.parametrize(
    "args",
    [
        {"word": "a", "docs_count": 0},
        {"word": "a", "docs_start": 0},
        {"word": "a", "sort_spec": "XX&a=b"},
        {"word": "a", "lastvalue": "Z"},
    ],
)
def test_keyword_args_are_validated(args):
    from pydantic import ValidationError

    from langchain_kipris_tools.kipris_tools.korean.patent_keyword_search_tool import PatentKeywordSearchArgs

    with pytest.raises(ValidationError):
        PatentKeywordSearchArgs(**args)


def test_applicant_docs_count_range():
    from pydantic import ValidationError

    from langchain_kipris_tools.kipris_tools.korean.applicant_search_tool import PatentApplicantSearchArgs

    # 실서버 확인: 한 번에 최대 500건 (1000을 요청해도 500건만 반환)
    assert PatentApplicantSearchArgs(applicant="삼성", docs_count=500).docs_count == 500
    with pytest.raises(ValidationError):
        PatentApplicantSearchArgs(applicant="삼성", docs_count=501)


# ---- API 키 인코딩 / camelcase / 키별 도구 / 버전 ----
def test_api_key_is_encoded_once(monkeypatch):
    urls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: urls.append(url) or {})
    for raw in ("SECRET+KEY/abc==", "SECRET%2BKEY%2Fabc%3D%3D"):
        abs_class.ABSKiprisAPI(api_key=raw).common_call("http://x/y", word="a")
        assert urls[-1].endswith("accessKey=SECRET%2BKEY%2Fabc%3D%3D")


def test_camelcase_without_stringcase():
    assert abs_class.camelcase("docs_start") == "docsStart"
    assert abs_class.camelcase("rightHoler") == "rightHoler"
    assert abs_class.camelcase("international_open_number") == "internationalOpenNumber"


def test_tool_collections_use_their_own_keys(monkeypatch):
    from langchain_kipris_tools import LangChainKiprisKoreanTools

    monkeypatch.delenv("KIPRIS_API_KEY", raising=False)
    a, b = LangChainKiprisKoreanTools(), LangChainKiprisKoreanTools()
    a.set_api_key("key-a")
    b.set_api_key("key-b")
    assert {t.api.api_key for t in a.get_tools()} == {"key-a"}
    assert {t.api.api_key for t in b.get_tools()} == {"key-b"}  # 마지막 set_api_key가 전역으로 덮어쓰지 않는다


def test_version_comes_from_package_metadata():
    import langchain_kipris_tools

    from importlib.metadata import version

    assert langchain_kipris_tools.__version__ == version("langchain-kipris-tools")


# ---- Redis: 인덱스/삭제/TTL/제한 ----


# ---- 실서버 확인으로 밝혀진 요청 파라미터 이름 (이전 이름은 INVALID_REQUEST_PARAMETER_ERROR) ----
@pytest.mark.parametrize(
    "legacy, actual",
    [
        ("abst_cont", "astrtCont"),
        ("inventor", "inventors"),
        ("right_holder", "rightHoler"),
        ("international_open_number", "internationOpenNumber"),
        ("international_open_date", "internationOpenDate"),
    ],
)
def test_patent_search_param_names_match_server(monkeypatch, legacy, actual):
    from langchain_kipris_tools.kipris_api.korean import PatentSearchAPI

    urls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: urls.append(url) or {})
    PatentSearchAPI().search("", **{legacy: "값"})  # 기존 이름도 별칭으로 계속 동작
    assert f"{actual}=" in urls[-1] and f"{legacy}=" not in urls[-1]


def test_patent_search_tool_schema_uses_server_names():
    from langchain_kipris_tools.kipris_tools.korean.patent_search_tool import PatentSearchArgs

    fields = set(PatentSearchArgs.model_fields)
    assert {"astrt_cont", "inventors", "right_holer", "internation_open_number", "internation_open_date"} <= fields
    assert not ({"abst_cont", "inventor", "right_holder", "international_open_number", "international_open_date"} & fields)
