"""도구를 ToolNode/그래프에 붙이고 checkpointer와 함께 실행하는 통합 테스트.

단위 테스트만으로는 ToolMessage.artifact가 직렬화되는지(= checkpointer와 같이 쓸 수 있는지)를 알 수 없다.
"""
import pytest

pytest.importorskip("langgraph")
fakeredis = pytest.importorskip("fakeredis")

from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.graph import END, START, MessagesState, StateGraph  # noqa: E402
from langgraph.prebuilt import ToolNode  # noqa: E402

from langchain_kipris_tools import (  # noqa: E402
    ForeignPatentFreeSearchTool,
    KoreanPatentApplicationNumberSearchTool,
    KoreanPatentDetailSearchTool,
    KoreanPatentKeywordSearchTool,
    KoreanPatentSearchTool,
)
from langchain_kipris_tools.kipris_api import abs_class  # noqa: E402
from langchain_kipris_tools.langgraph_ext.redis_checkpoint import AsyncRedisSaver, RedisSaver  # noqa: E402

ROWS = {"response": {"header": {"resultCode": "00"}, "body": {"items": {"PatentUtilityInfo": [
    {"ApplicationNumber": "1020250010491", "InventionName": "발명", "Abstract": "개요", "Applicant": "삼성"},
    {"ApplicationNumber": "1020250010492", "InventionName": "발명2", "Abstract": "개요2", "Applicant": "삼성"},
]}}}}  # fmt: skip


@pytest.fixture(autouse=True)
def fake_server(monkeypatch):
    monkeypatch.setenv("KIPRIS_API_KEY", "k")
    urls = []
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: urls.append(url) or ROWS)
    return urls


def build_graph(tool, args, saver=None):
    def agent(state):
        return {"messages": [AIMessage("", tool_calls=[{"name": tool.name, "args": args, "id": "call-1"}])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode([tool]))
    graph.add_edge(START, "agent")
    graph.add_edge("agent", "tools")
    graph.add_edge("tools", END)
    return graph.compile(checkpointer=saver)


def config(thread="t"):
    return {"configurable": {"thread_id": thread}}


def tool_message(result):
    return result["messages"][-1]


@pytest.mark.parametrize("saver_factory", [lambda: None, InMemorySaver, lambda: RedisSaver(fakeredis.FakeRedis())], ids=["no-saver", "memory", "redis"])
def test_tool_runs_in_graph_with_checkpointer(saver_factory):
    saver = saver_factory()
    graph = build_graph(KoreanPatentKeywordSearchTool(), {"word": "이차전지"}, saver)
    result = graph.invoke({"messages": [HumanMessage("q")]}, config() if saver else None)
    msg = tool_message(result)
    assert [r["출원번호"] for r in __import__("json").loads(msg.content)] == ["1020250010491", "1020250010492"]
    if saver:  # 저장된 상태를 다시 읽을 수 있어야 한다
        state = graph.get_state(config())
        assert tool_message(state.values).artifact == msg.artifact
        assert len(list(graph.get_state_history(config()))) >= 3


@pytest.mark.parametrize("tool_cls, args", [
    (KoreanPatentKeywordSearchTool, {"word": "x"}),
    (KoreanPatentSearchTool, {"applicant": "삼성"}),
    (KoreanPatentApplicationNumberSearchTool, {"application_number": "1020250010491"}),
    (ForeignPatentFreeSearchTool, {"free": "battery"}),
])  # fmt: skip
def test_every_dataframe_tool_is_checkpoint_safe(tool_cls, args):
    graph = build_graph(tool_cls(), args, InMemorySaver())
    graph.invoke({"messages": [HumanMessage("q")]}, config())  # TypeError: not msgpack serializable 이면 실패


def test_detail_tool_dict_artifact_is_checkpoint_safe(monkeypatch):
    monkeypatch.setattr(abs_class, "get_response", lambda url, **kw: {"response": {"body": {"item": {"title": "t"}}}})
    graph = build_graph(KoreanPatentDetailSearchTool(), {"application_number": "1020250010491"}, InMemorySaver())
    assert tool_message(graph.invoke({"messages": [HumanMessage("q")]}, config())).artifact == {"title": "t"}


@pytest.mark.asyncio
async def test_tool_runs_with_async_redis_saver():
    graph = build_graph(KoreanPatentKeywordSearchTool(), {"word": "x"}, AsyncRedisSaver(fakeredis.FakeAsyncRedis()))
    result = await graph.ainvoke({"messages": [HumanMessage("q")]}, config())
    assert len(tool_message(result).artifact) == 2
    assert len([s async for s in graph.aget_state_history(config())]) >= 3


# ---- 입력 오류는 그래프를 중단시키지 않고 LLM에 전달된다 ----
@pytest.mark.parametrize("tool_cls, args, expected", [
    (KoreanPatentKeywordSearchTool, {}, "word is required"),
    (KoreanPatentSearchTool, {}, "you must provide word or other search fields"),
    (KoreanPatentDetailSearchTool, {}, "you must provide application_number"),
    (ForeignPatentFreeSearchTool, {}, "free is required"),
    (KoreanPatentKeywordSearchTool, {"word": "x", "docs_count": 501}, "less than or equal to 500"),
    (KoreanPatentKeywordSearchTool, {"word": "x", "sort_spec": "XX"}, "sort_spec"),
])  # fmt: skip
def test_input_errors_become_messages_not_crashes(fake_server, tool_cls, args, expected):
    graph = build_graph(tool_cls(), args, InMemorySaver())
    msg = tool_message(graph.invoke({"messages": [HumanMessage("q")]}, config()))
    assert msg.status == "error" and expected in msg.content
    assert fake_server == []  # 잘못된 입력으로는 서버를 호출하지 않는다


# ---- 고급검색: 예전 이름은 변환, 알 수 없는 필드는 거부 (조용히 버리지 않는다) ----
def test_advanced_search_legacy_names_are_translated(fake_server):
    tool = KoreanPatentSearchTool()
    tool.invoke({"name": tool.name, "args": {"word": "x", "inventor": "홍길동", "abst_cont": "초록", "right_holder": "권리자"}, "id": "1", "type": "tool_call"})
    params = {kv.split("=")[0] for kv in fake_server[0].split("?", 1)[1].split("&")}
    assert {"inventors", "astrtCont", "rightHoler"} <= params
    assert not ({"inventor", "abstCont", "rightHolder"} & params)


def test_advanced_search_unknown_field_is_rejected_not_dropped(fake_server):
    tool = KoreanPatentSearchTool()
    msg = tool.invoke({"name": tool.name, "args": {"word": "x", "bogus_field": "v"}, "id": "1", "type": "tool_call"})
    assert "bogus_field" in msg.content and fake_server == []


# ---- 출원번호: 설명대로 하이픈/공백 허용 ----
@pytest.mark.parametrize("raw", ["10-2025-0010491", " 1020250010491 ", "1020250010491"])
def test_application_number_is_normalized(fake_server, raw):
    tool = KoreanPatentApplicationNumberSearchTool()
    tool.invoke({"name": tool.name, "args": {"application_number": raw}, "id": "1", "type": "tool_call"})
    assert "applicationNumber=1020250010491&" in fake_server[0]


@pytest.mark.parametrize("tool_cls", [KoreanPatentApplicationNumberSearchTool, KoreanPatentDetailSearchTool])
@pytest.mark.parametrize("bad", ["12345", "10202500104911", "10-2025-001049A"])
def test_application_number_invalid_values_are_rejected(fake_server, tool_cls, bad):
    tool = tool_cls()
    msg = tool.invoke({"name": tool.name, "args": {"application_number": bad}, "id": "1", "type": "tool_call"})
    assert "13 digits" in msg.content and fake_server == []


def test_detail_and_summary_accept_hyphenated_number(monkeypatch, fake_server):
    tool = KoreanPatentDetailSearchTool()
    tool.invoke({"name": tool.name, "args": {"application_number": "10-2025-0010491"}, "id": "1", "type": "tool_call"})
    assert "applicationNumber=1020250010491&" in fake_server[0]
