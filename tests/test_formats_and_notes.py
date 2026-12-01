"""실서버로 확인한 입력 형식 정규화, 자유검색 필드 검증, 도구 설명 안내문 테스트."""
import pytest

from langchain_kipris_tools import (
    ForeignPatentApplicantSearchTool,
    ForeignPatentFreeSearchTool,
    KoreanPatentApplicantSearchTool,
    KoreanPatentApplicationNumberSearchTool,
    KoreanPatentDetailSearchTool,
    KoreanPatentKeywordSearchTool,
    KoreanPatentRighterSearchTool,
    KoreanPatentSearchTool,
    KoreanPatentSummarySearchTool,
    LangChainKiprisTools,
)
from langchain_kipris_tools.kipris_api import abs_class
from langchain_kipris_tools.kipris_api.korean import PatentFreeSearchAPI, PatentSearchAPI
from langchain_kipris_tools.kipris_api.korean.codes import SEARCH_FIELDS, normalize_search_params


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")


@pytest.fixture
def urls(monkeypatch):
    seen = []
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: seen.append(url) or {})
    return seen


# ---- 정규화 ----
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("20250123", "20250123"),
        ("2025-01-23", "20250123"),
        ("2025.01.23", "20250123"),
        ("2025/01/23", "20250123"),
        ("20250101~20250131", "20250101~20250131"),
        ("2025-01-01 ~ 2025-01-31", "20250101~20250131"),
        ("  20250123  ", "20250123"),
    ],
)
def test_date_values_are_normalized(raw, expected):
    assert normalize_search_params({"application_date": raw}) == {"application_date": expected}


def test_aliases_strip_and_unknown_fields():
    assert normalize_search_params({"inventor": " 홍길동 ", "abst_cont": "x"}) == {"inventors": "홍길동", "astrt_cont": "x"}
    with pytest.raises(ValueError, match="unknown search field 'bogus'"):
        normalize_search_params({"bogus": "x"})
    assert "inventors" in SEARCH_FIELDS and "inventor" not in SEARCH_FIELDS and len(SEARCH_FIELDS) == 21


def test_non_date_values_are_not_mangled():
    assert normalize_search_params({"ipc_number": "H01M 4/62", "application_number": "10-2025-0010491"}) == {
        "ipc_number": "H01M 4/62",
        "application_number": "10-2025-0010491",
    }


def test_common_call_strips_whitespace(urls):
    abs_class.ABSKiprisAPI().common_call("http://x/y", application_number="1020250010491 ", word=" a ")
    assert "applicationNumber=1020250010491&" in urls[0] and "word=a&" in urls[0]


# ---- 자유검색: 필드 처리 ----
def test_free_search_sends_filters_with_server_names(urls):
    PatentFreeSearchAPI().search("이차전지", inventor="홍길동", application_date="2025-01-01~2025-01-31", abst_cont="x")
    url = urls[0]
    assert "inventors=" in url and "applicationDate=20250101~20250131" in url and "astrtCont=x" in url
    params = {kv.split("=")[0] for kv in url.split("?", 1)[1].split("&")}
    assert not ({"inventor", "abstCont"} & params)  # 이전 이름은 서버로 나가지 않는다


def test_free_search_rejects_unknown_fields_instead_of_silently_ignoring(urls):
    with pytest.raises(ValueError, match="unknown search field"):
        PatentFreeSearchAPI().search("이차전지", bogus_field="x")
    assert urls == []  # 서버로 요청을 보내지 않는다


@pytest.mark.parametrize("word", ["", "   "])
def test_free_search_requires_word(urls, word):
    with pytest.raises(ValueError, match="word is required"):
        PatentFreeSearchAPI().search(word)
    assert urls == []


def test_advanced_search_normalizes_dates(urls):
    PatentSearchAPI().search("", application_date="2025-01-23")
    assert "applicationDate=20250123" in urls[0]


# ---- 도구 설명: 호출 제한/형식 안내 ----
ALL_TOOLS = [
    KoreanPatentKeywordSearchTool, KoreanPatentSearchTool, KoreanPatentApplicantSearchTool, KoreanPatentRighterSearchTool,
    KoreanPatentApplicationNumberSearchTool, KoreanPatentSummarySearchTool, KoreanPatentDetailSearchTool,
    ForeignPatentFreeSearchTool, ForeignPatentApplicantSearchTool,
]  # fmt: skip


@pytest.mark.parametrize("tool_cls", ALL_TOOLS)
def test_every_tool_description_mentions_rate_limit(tool_cls):
    description = tool_cls().description
    assert "100 calls per second" in description and "초당 100회" in description


def test_all_twelve_tools_have_rate_limit_note():
    tools = LangChainKiprisTools().get_tools()
    assert len(tools) == 12
    assert all("초당 100회" in t.description for t in tools)


SEARCH_TOOLS = [KoreanPatentKeywordSearchTool, KoreanPatentSearchTool, KoreanPatentApplicantSearchTool,
                KoreanPatentRighterSearchTool, KoreanPatentApplicationNumberSearchTool]  # fmt: skip


@pytest.mark.parametrize("tool_cls", SEARCH_TOOLS)
def test_korean_search_tools_explain_common_options(tool_cls):
    d = tool_cls().description
    for hint in ("lastvalue", "sort_spec", "at most 500"):
        assert hint in d, hint


def test_field_format_notes_only_on_the_tool_that_has_those_fields():
    # 날짜/IPC/등록번호 필터는 korean_patent_search 에만 있다. 다른 도구 설명에 그 필드 안내가 있으면 LLM이 시도한다.
    assert all(h in KoreanPatentSearchTool().description for h in ("YYYYMMDD", "1012345670000", "H01M", "13 digits"))
    for tool_cls in SEARCH_TOOLS:
        if tool_cls is KoreanPatentSearchTool:
            continue
        d = tool_cls().description
        assert "YYYYMMDD" not in d and "H01M" not in d and "1012345670000" not in d, tool_cls.__name__
    assert "13 digits" in KoreanPatentApplicationNumberSearchTool().description


@pytest.mark.parametrize("tool_cls", [KoreanPatentSummarySearchTool, KoreanPatentDetailSearchTool])
def test_application_number_tools_explain_format(tool_cls):
    assert "13 digits" in tool_cls().description


def test_advanced_search_field_descriptions_have_formats():
    schema = KoreanPatentSearchTool().args_schema.model_fields
    assert "YYYYMMDD" in schema["application_date"].description
    assert "13 digits" in schema["application_number"].description
    assert "1012345670000" in schema["register_number"].description
    assert "H01M" in schema["ipc_number"].description


def test_foreign_tool_descriptions_explain_collection_codes():
    for cls in (ForeignPatentFreeSearchTool, ForeignPatentApplicantSearchTool):
        assert "collection_values" in cls().description and "US, EP, WO" in cls().description
