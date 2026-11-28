"""네트워크 없이 동작하는 단위 테스트 (get_response를 모킹)."""
import logging

import pytest

from langchain_kipris_tools.kipris_api import abs_class
from langchain_kipris_tools.kipris_api.abs_class import ABSKiprisAPI, mask_api_key
from langchain_kipris_tools.kipris_api.korean import (
    PatentApplicantSearchAPI,
    PatentFreeSearchAPI,
)
from langchain_kipris_tools.kipris_api.utils import get_nested_key_value
from langchain_kipris_tools.kipris_tools import (
    KoreanPatentKeywordSearchTool,
    KoreanPatentSearchTool,
)


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake(url):
        calls.append(url)
        return {}

    monkeypatch.setattr(abs_class, "get_response", fake)
    return calls


def test_import_and_tool_creation_without_key(monkeypatch):
    # 키가 없어도 import는 되어야 하고, 도구 생성 시점에만 키를 요구한다.
    monkeypatch.delenv("KIPRIS_API_KEY", raising=False)
    monkeypatch.setattr(abs_class, "load_dotenv", lambda *a, **k: None)
    with pytest.raises(ValueError):
        KoreanPatentKeywordSearchTool()
    monkeypatch.setenv("KIPRIS_API_KEY", "late-key")
    assert KoreanPatentKeywordSearchTool().api.api_key == "late-key"


def test_api_key_kwarg_none_falls_back_to_env(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "env-key")
    assert ABSKiprisAPI(api_key=None).api_key == "env-key"


def test_common_call_encodes_values_once_and_hides_key(monkeypatch, captured, caplog):
    monkeypatch.setenv("KIPRIS_API_KEY", "SECRET")
    with caplog.at_level(logging.INFO):
        PatentApplicantSearchAPI().search("삼성 전자&x=1", patent=True)
    url = captured[0]
    assert "applicant=%EC%82%BC%EC%84%B1%20%EC%A0%84%EC%9E%90%26x%3D1" in url
    assert "patent=true" in url and "utility=true" in url
    assert "accessKey=SECRET" in url
    assert "SECRET" not in caplog.text


def test_mask_api_key():
    assert mask_api_key("http://a/b?x=1&ServiceKey=abc") == "http://a/b?x=1&ServiceKey=***"


def test_free_search_uses_docs_params_and_dedups(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    item = {"ApplicationNumber": "1", "InventionName": "a", "Applicant": "x"}
    monkeypatch.setattr(
        abs_class,
        "get_response",
        lambda url: {"response": {"body": {"items": {"PatentUtilityInfo": [item, item]}}}},
    )
    df = PatentFreeSearchAPI().search("배터리", docs_start=3, docs_count=5)
    assert list(df["출원번호"]) == ["1"]  # 중복 제거, KeyError 없음
    assert "발명의 제목" in df.columns


def test_free_search_params_in_url(monkeypatch, captured):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    PatentFreeSearchAPI().search("배터리", docs_start=3, docs_count=5)
    assert "docsStart=3" in captured[0] and "docsCount=5" in captured[0]


def test_patent_search_tool_requires_some_field(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    tool = KoreanPatentSearchTool()
    # 입력 오류는 예외가 아니라 LLM에 전달되는 오류 메시지가 된다 (handle_tool_error)
    assert "you must provide word or other search fields" in tool.run({"word": "", "applicant": ""})
    with pytest.raises(ValueError):  # _run을 직접 부르면 ValueError(하위 호환)이자 ToolException
        tool._run(word="")


def test_patent_search_tool_accepts_none_fields(monkeypatch, captured):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    tool = KoreanPatentSearchTool()
    result = tool.run({"word": "", "applicant": "현대자동차", "inventors": None})
    assert result == "[]"  # LLM에는 JSON 문자열이 전달된다
    assert "applicant=" in captured[0] and "inventor" not in captured[0]


def test_get_nested_key_value_non_dict_is_safe():
    assert get_nested_key_value({"a": "text"}, "a.b", default_value="d") == "d"


def test_langgraph_ext_imports():
    pytest.importorskip("langgraph")
    pytest.importorskip("redis")
    from langchain_kipris_tools.langgraph_ext.node import NodeTemplate
    from langchain_kipris_tools.langgraph_ext.redis_checkpoint import (
        AsyncRedisSaver,
        RedisSaver,
    )

    assert NodeTemplate and RedisSaver and AsyncRedisSaver
