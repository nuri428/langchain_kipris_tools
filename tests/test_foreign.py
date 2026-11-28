"""해외 특허 검색 API 5종 단위 테스트 (get_response 모킹)."""
import pandas as pd
import pytest

from langchain_kipris_tools.kipris_api import abs_class
from langchain_kipris_tools.kipris_api.foreign import (
    ForeignPatentApplicantSearchAPI,
    ForeignPatentApplicationNumberSearchAPI,
    ForeignPatentFreeSearchAPI,
    ForeignPatentInternationalApplicationNumberSearchAPI,
    ForeignPatentInternationalOpenNumberSearchAPI,
)

CASES = [
    (ForeignPatentFreeSearchAPI, "free", "free"),
    (ForeignPatentApplicantSearchAPI, "applicant", "applicant"),
    (ForeignPatentApplicationNumberSearchAPI, "application_number", "applicationNumber"),
    (ForeignPatentInternationalApplicationNumberSearchAPI, "international_application_number", "internationalApplicationNumber"),
    (ForeignPatentInternationalOpenNumberSearchAPI, "international_open_number", "internationalOpenNumber"),
]
ids = [c[0].__name__ for c in CASES]


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")


def fake_response(payload):
    return lambda url: {"response": {"body": {"items": {"searchResult": payload}}}} if payload is not None else {}


@pytest.mark.parametrize("cls, arg, query_name", CASES, ids=ids)
def test_url_contains_encoded_query(monkeypatch, cls, arg, query_name):
    urls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url: urls.append(url) or {})
    cls().search(**{arg: "PCT/US 2020&1"}, current_page=2, collection_values="EP", sort_state=False)
    url = urls[0]
    assert f"{query_name}=PCT%2FUS%202020%261" in url
    assert "currentPage=2" in url and "collectionValues=EP" in url
    assert "sortState=false" in url and "accessKey=k" in url


@pytest.mark.parametrize("cls, arg, _", CASES, ids=ids)
def test_dict_result_becomes_single_row(monkeypatch, cls, arg, _):
    monkeypatch.setattr(abs_class, "get_response", fake_response({"title": "t"}))
    df = cls().search(**{arg: "x"})
    assert isinstance(df, pd.DataFrame) and len(df) == 1


@pytest.mark.parametrize("cls, arg, _", CASES, ids=ids)
def test_list_result_and_empty_result(monkeypatch, cls, arg, _):
    monkeypatch.setattr(abs_class, "get_response", fake_response([{"t": 1}, {"t": 2}]))
    assert len(cls().search(**{arg: "x"})) == 2
    monkeypatch.setattr(abs_class, "get_response", fake_response(None))
    assert cls().search(**{arg: "x"}).empty


@pytest.mark.parametrize("cls, arg, _", CASES, ids=ids)
@pytest.mark.parametrize("kwargs", [{"collection_values": "XX"}, {"sort_field": "ZZ"}])
def test_invalid_codes_raise(cls, arg, _, kwargs):
    with pytest.raises(ValueError):
        cls().search(**{arg: "x"}, **kwargs)
