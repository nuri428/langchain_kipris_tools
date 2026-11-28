"""한국 특허 API 나머지, 최상위 도구 모음, NodeTemplate 테스트."""
import json
import pytest

from langchain_kipris_tools import LangChainKiprisForeignTools, LangChainKiprisKoreanTools
from langchain_kipris_tools.kipris_api import abs_class
from langchain_kipris_tools.kipris_api.korean import (
    PatentApplicationNumberSearchAPI,
    PatentDetailSearchAPI,
    PatentRighterSearchAPI,
    PatentSummarySearchAPI,
)


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")


def respond(monkeypatch, payload):
    urls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url: urls.append(url) or payload)
    return urls


LIST_CASES = [
    (PatentApplicationNumberSearchAPI, {"application_number": "1020250010491"}, "applicationNumber=1020250010491"),
    (PatentRighterSearchAPI, {"rightHoler": "삼성 전자"}, "rightHoler=%EC%82%BC%EC%84%B1%20%EC%A0%84%EC%9E%90"),
]


@pytest.mark.parametrize("cls, kwargs, expected", LIST_CASES)
def test_list_style_apis(monkeypatch, cls, kwargs, expected):
    payload = {"response": {"body": {"items": {"PatentUtilityInfo": {"ApplicationNumber": "1"}}}}}
    urls = respond(monkeypatch, payload)
    df = cls().search(**kwargs, patent=True, utility=False, desc_sort=True)
    assert len(df) == 1
    assert expected in urls[0]
    assert "patent=true" in urls[0] and "utility=false" in urls[0] and "descSort=true" in urls[0]
    respond(monkeypatch, {})
    assert cls().search(**kwargs).empty


def test_summary_api(monkeypatch):
    urls = respond(monkeypatch, {"response": {"body": {"items": {"item": [{"a": 1}, {"a": 2}]}}}})
    assert len(PatentSummarySearchAPI().search("1020250010491")) == 2
    assert "ServiceKey=k" in urls[0] and "applicationNumber=1020250010491" in urls[0]
    respond(monkeypatch, {})
    assert PatentSummarySearchAPI().search("1").empty
    with pytest.raises(ValueError):
        PatentSummarySearchAPI().search("")


def test_detail_api(monkeypatch):
    urls = respond(monkeypatch, {"response": {"body": {"item": {"title": "t"}}}})
    assert PatentDetailSearchAPI().search("1020250010491") == {"title": "t"}
    assert "ServiceKey=k" in urls[0]
    respond(monkeypatch, {})
    assert PatentDetailSearchAPI().search("1") == {}
    with pytest.raises(ValueError):
        PatentDetailSearchAPI().search("")


def test_tool_collections_and_set_api_key(monkeypatch):
    monkeypatch.delenv("KIPRIS_API_KEY")
    korean, foreign = LangChainKiprisKoreanTools(), LangChainKiprisForeignTools()
    korean.set_api_key("new-key")
    assert [t.name for t in korean.get_tools()]  # 키 설정 후 생성되므로 성공해야 한다
    assert len(korean.get_tools()) == 7
    assert len(foreign.get_tools()) == 5
    assert all(t.api.api_key == "new-key" for t in korean.get_tools())
    assert len({t.name for t in korean.get_tools() + foreign.get_tools()}) == 12  # 이름 중복 없음


def test_node_template_lifecycle():
    from langchain_kipris_tools.langgraph_ext.node import NodeTemplate

    calls = []

    class Node(NodeTemplate):
        def _pre_execute(self, state, **kwargs):
            calls.append("pre")

        def execute(self, state, **kwargs):
            calls.append("run")
            return {"n": state["n"] + 1}

        def _post_execute(self, state, **kwargs):
            calls.append("post")

    assert Node()({"n": 1}) == {"n": 2}
    assert calls == ["pre", "run", "post"]
    with pytest.raises(TypeError):
        NodeTemplate()


FOREIGN_TOOLS = [
    ("ForeignPatentFreeSearchTool", "free"),
    ("ForeignPatentApplicantSearchTool", "applicant"),
    ("ForeignPatentApplicationNumberSearchTool", "application_number"),
    ("ForeignPatentInternationalApplicationNumberSearchTool", "international_application_number"),
    ("ForeignPatentInternationalOpenNumberSearchTool", "international_open_number"),
]


@pytest.mark.parametrize("name, field", FOREIGN_TOOLS)
def test_foreign_tools_run_and_validate(monkeypatch, name, field):
    import langchain_kipris_tools as pkg

    respond(monkeypatch, {"response": {"body": {"items": {"searchResult": {"t": 1}}}}})
    tool = getattr(pkg, name)()
    assert json.loads(tool.run({field: "abc"})) == [{"t": 1}]
    assert "is required" in tool.run({field: ""})
    # 스키마(Literal) 단계에서 거부되고, 어떤 필드가 왜 틀렸는지 LLM에 전달된다
    assert "collection_values" in tool.run({field: "abc", "collection_values": "XX"})
    assert "sort_field" in tool.run({field: "abc", "sort_field": "ZZ"})
    assert "current_page" in tool.run({field: "abc", "current_page": 0})
    with pytest.raises(ValueError):  # 하위 호환: _run 직접 호출은 ValueError
        tool._run(**{field: ""})
