"""실제 KIPRIS 서버를 호출하는 테스트. 기본 실행에서는 제외된다.

    uv run pytest -m live

프로젝트 루트의 .env 또는 환경변수에 KIPRIS_API_KEY가 있어야 하며, 없으면 자동으로 skip 된다.
읽기 전용 호출만 하고 호출 수를 최소화한다.
"""
import json
import logging
import os

import pytest
from dotenv import find_dotenv, load_dotenv

from langchain_kipris_tools import (
    ForeignPatentFreeSearchTool,
    KoreanPatentApplicantSearchTool,
    KoreanPatentDetailSearchTool,
    KoreanPatentKeywordSearchTool,
    KoreanPatentSearchTool,
    KoreanPatentSummarySearchTool,
)
from langchain_kipris_tools.kipris_api.foreign import (
    ForeignPatentApplicantSearchAPI,
    ForeignPatentApplicationNumberSearchAPI,
    ForeignPatentFreeSearchAPI,
)
from langchain_kipris_tools.kipris_api.korean import (
    PatentApplicantSearchAPI,
    PatentApplicationNumberSearchAPI,
    PatentDetailSearchAPI,
    PatentFreeSearchAPI,
    PatentRighterSearchAPI,
    PatentSearchAPI,
    PatentSummarySearchAPI,
)
from langchain_kipris_tools.kipris_api.abs_class import encode_api_key
from langchain_kipris_tools.kipris_api.utils import KiprisAPIError
from langchain_kipris_tools.kipris_tools.korean.patent_search_tool import PatentSearchArgs

load_dotenv(find_dotenv(usecwd=True))
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.getenv("KIPRIS_API_KEY"), reason="KIPRIS_API_KEY is not set"),
]

# 샘플 값 (필드 종류별)
SAMPLE = {"date": "20250123", "number": "1020250010491", "text": "삼성전자"}


@pytest.fixture(scope="module")
def sample_application_number():
    df = PatentFreeSearchAPI().search("이차전지", docs_count=3)
    assert not df.empty
    return df["출원번호"].iloc[0]


@pytest.fixture(autouse=True)
def _no_key_in_logs(caplog):
    caplog.set_level(logging.DEBUG)
    yield
    key = os.environ["KIPRIS_API_KEY"]
    # 원문과 URL 인코딩된 형태(urllib3 DEBUG 로그가 쓰는 형태) 모두 로그에 없어야 한다.
    assert key not in caplog.text and encode_api_key(key) not in caplog.text


# ---- 한국 ----
def test_korean_free_search_columns():
    df = PatentFreeSearchAPI().search("이차전지", docs_count=3)
    assert 0 < len(df) <= 3
    assert {"출원번호", "발명의 제목", "발명의 개요", "출원인"} <= set(df.columns)


@pytest.mark.parametrize("cls, arg", [(PatentApplicantSearchAPI, "applicant"), (PatentRighterSearchAPI, "rightHoler")])
def test_korean_list_apis(cls, arg):
    df = cls().search(**{arg: "삼성전자"}, docs_count=3)
    assert 0 < len(df) <= 3 and "ApplicationNumber" in df.columns


def test_korean_application_number_summary_detail(sample_application_number):
    assert len(PatentApplicationNumberSearchAPI().search(sample_application_number)) == 1
    assert not PatentSummarySearchAPI().search(sample_application_number).empty
    detail = PatentDetailSearchAPI().search(sample_application_number)
    assert isinstance(detail, dict) and detail


def test_no_result_is_empty_not_error():
    assert PatentFreeSearchAPI().search("zzqqxx없는검색어zzqq").empty


# ---- 고급검색: 도구 스키마의 모든 검색 필드를 서버가 받아들이는가 ----
_NON_FIELD = {"word", "patent", "utility", "lastvalue", "page_no", "num_of_rows", "desc_sort", "sort_spec"}
_SEARCH_FIELDS = [n for n in PatentSearchArgs.model_fields if n not in _NON_FIELD]


def _sample_for(name: str) -> str:
    if name.endswith("_date"):
        return SAMPLE["date"]
    if name == "register_number":
        return "1012345670000"  # 등록번호 형식
    if name.endswith("_number"):
        return SAMPLE["number"]
    return SAMPLE["text"] if name in ("applicant", "inventors", "agent", "right_holer") else "이차전지"


@pytest.mark.parametrize("field", _SEARCH_FIELDS)
def test_advanced_search_field_names_are_accepted_by_server(field):
    try:
        PatentSearchAPI().search("", num_of_rows=1, **{field: _sample_for(field)})
    except KiprisAPIError as e:
        pytest.fail(f"server rejected parameter '{field}': {e}")


def test_advanced_search_filters_actually_apply():
    df = PatentSearchAPI().search("", applicant="삼성전자", num_of_rows=20)
    names = df["applicantName"].dropna()  # 일부 행은 출원인명이 비어 있을 수 있다 (데이터에 따라 달라진다)
    assert len(names) >= 1 and all("삼성전자" in n for n in names)


# ---- 오류 응답이 예외로 드러나는가 (이전에는 빈 결과로 묻혔다) ----
@pytest.mark.parametrize(
    "call",
    [
        lambda: PatentFreeSearchAPI(api_key="bad-key").search("이차전지"),  # openapi/rest 계열
        lambda: PatentApplicantSearchAPI(api_key="bad-key").search("삼성전자"),
        lambda: PatentSearchAPI(api_key="bad-key").search("이차전지"),  # kipo-api 계열
        lambda: ForeignPatentFreeSearchAPI(api_key="bad-key").search("battery"),
    ],
)
def test_invalid_key_raises_with_service_code(call):
    with pytest.raises(KiprisAPIError, match=r"\[30\]") as exc:
        call()
    assert "bad-key" not in str(exc.value)


# ---- 해외 ----
def test_foreign_free_applicant_and_application_number():
    free = ForeignPatentFreeSearchAPI().search("battery")
    assert not free.empty and "applicationNo" in free.columns
    assert not ForeignPatentApplicantSearchAPI().search("samsung").empty
    app_no = free["applicationNo"].dropna().iloc[0]
    assert not ForeignPatentApplicationNumberSearchAPI().search(app_no).empty


# ---- 도구 경로(tool call) ----
def _call(tool, args):
    return tool.invoke({"name": tool.name, "args": args, "id": "1", "type": "tool_call"})


def test_tools_return_complete_json_and_artifact(sample_application_number):
    msg = _call(KoreanPatentKeywordSearchTool(), {"word": "이차전지", "docs_count": 3})
    rows = json.loads(msg.content)
    assert 0 < len(rows) <= 3 and {"출원번호", "발명의 제목"} <= set(rows[0])
    assert len(msg.artifact) == len(rows)

    assert json.loads(_call(KoreanPatentApplicantSearchTool(), {"applicant": "삼성전자", "docs_count": 2}).content)
    assert json.loads(_call(KoreanPatentSearchTool(), {"applicant": "현대자동차", "num_of_rows": 2}).content)
    assert json.loads(_call(KoreanPatentSummarySearchTool(), {"application_number": sample_application_number}).content)
    assert json.loads(_call(KoreanPatentDetailSearchTool(), {"application_number": sample_application_number}).content)
    assert json.loads(_call(ForeignPatentFreeSearchTool(), {"free": "battery"}).content)


def test_tool_reports_service_error_as_message_not_exception():
    tool = KoreanPatentKeywordSearchTool(api=PatentFreeSearchAPI(api_key="bad-key"))
    msg = _call(tool, {"word": "이차전지"})
    assert "[30]" in msg.content and "bad-key" not in msg.content


# ---- 자유검색(freeSearchInfo): 필터/건수/형식 (실서버 확인 사항 회귀 방지) ----
def _total(**filters) -> int:
    api = PatentFreeSearchAPI()
    params = {"word": "이차전지", "docs_count": 1, **filters}
    return int(api.common_call(api.api_url, **params)["response"]["body"]["items"]["TotalSearchCount"])


def test_free_search_filters_narrow_results():
    base = _total()
    assert _total(applicant="삼성전자") < base
    assert _total(application_date="20250123") < base
    assert _total(application_date="20250101~20250131") < base
    assert _total(ipc_number="A01B") < base


@pytest.mark.parametrize("field", _SEARCH_FIELDS)
def test_free_search_field_names_are_recognized(field):
    """모든 검색 필드가 자유검색에서 실제로 필터로 적용된다 (이전 이름처럼 조용히 무시되지 않는다)."""
    assert _total(**{field: _sample_for(field)}) != _total(), f"'{field}' was ignored by freeSearchInfo"


def test_free_search_old_names_are_translated_not_ignored():
    # 서버는 이전 이름(abst_cont 등)을 오류 없이 무시한다. 별칭 변환 덕분에 필터가 적용되어야 한다.
    assert PatentFreeSearchAPI().search("이차전지", inventor="홍길동", docs_count=1).empty
    base = PatentFreeSearchAPI().search("이차전지", docs_count=1)
    assert not base.empty


def test_iso_dates_are_accepted_through_normalization():
    # 서버는 '2025-01-23' 형식을 INVALID_REQUEST_PARAMETER_ERROR 로 거부한다.
    df = PatentSearchAPI().search("", application_date="2025-01-23", num_of_rows=3)
    assert not df.empty and set(df["applicationDate"]) == {"20250123"}


def test_docs_count_up_to_500_per_call():
    assert len(PatentFreeSearchAPI().search("이차전지", docs_count=200)) == 200
    assert len(PatentApplicantSearchAPI().search("삼성전자", docs_count=100)) == 100


def test_keyword_word_is_required():
    with pytest.raises(ValueError, match="word is required"):
        PatentFreeSearchAPI().search("")


@pytest.mark.parametrize("sort_spec", ["AD", "PD", "GD", "OPD", "FD", "FOD", "RD"])
def test_all_documented_sort_codes_are_accepted(sort_spec):
    assert PatentFreeSearchAPI().search("이차전지", docs_count=1, sort_spec=sort_spec) is not None


@pytest.mark.parametrize("lastvalue", ["", "A", "C", "F", "G", "I", "J", "R"])
def test_all_documented_status_codes_are_accepted(lastvalue):
    assert PatentFreeSearchAPI().search("이차전지", docs_count=1, lastvalue=lastvalue) is not None


def test_documented_number_formats_are_accepted():
    api = PatentSearchAPI()
    for field, value in [("application_number", "10-2025-0010491"), ("open_number", "1020250017736"),
                         ("register_number", "1012345670000"), ("ipc_number", "H01M 4/62")]:  # fmt: skip
        api.search("", num_of_rows=1, **{field: value})  # KiprisAPIError 가 나지 않아야 한다
