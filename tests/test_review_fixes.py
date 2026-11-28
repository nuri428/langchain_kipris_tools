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
        assert utils.get_response(URL) == {}
    assert "SECRET" not in caplog.text and "abc==" not in caplog.text


def test_mask_api_key_keeps_surrounding_text():
    masked = utils.mask_api_key(f"error for url: {URL} (Caused by X)")
    assert masked == "error for url: http://plus.kipris.or.kr/p?word=a&accessKey=*** (Caused by X)"
    assert abs_class.mask_api_key is utils.mask_api_key  # 기존 import 경로 호환


# ---- 2. LLM에 전달되는 도구 출력이 잘리지 않는다 ----
def _tool_call(name, args):
    return {"name": name, "args": args, "id": "call-1", "type": "tool_call"}


def test_tool_message_content_is_complete_json_and_artifact_is_dataframe(monkeypatch):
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
    assert isinstance(msg.artifact, pd.DataFrame) and len(msg.artifact) == 70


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
    assert content == "[]" and artifact.empty


# ---- 4. Redis 키 이스케이프 ----
fakeredis = pytest.importorskip("fakeredis")
from langchain_kipris_tools.langgraph_ext.redis_checkpoint import AsyncRedisSaver, RedisSaver  # noqa: E402
from langchain_kipris_tools.langgraph_ext.redis_checkpoint import util  # noqa: E402

TRICKY_THREADS = ["abc", "a*", "a?c", "user[1]", "user$1", "back\\slash", "한글 스레드", "a%2Ab"]


def _cp(cid):
    return {"v": 1, "id": cid, "ts": "t", "channel_values": {}, "channel_versions": {}, "versions_seen": {}, "updated_channels": None}


def _cfg(thread, ns="", cid=None):
    c = {"thread_id": thread, "checkpoint_ns": ns}
    if cid:
        c["checkpoint_id"] = cid
    return {"configurable": c}


def test_key_roundtrip_and_no_metacharacters():
    for part in TRICKY_THREADS + ["ns|node:1", ""]:
        key = util._make_redis_checkpoint_key(part, part, part)
        assert key.count("$") == 3
        assert not any(ch in key.split("$", 1)[1] for ch in "*?[]\\")
        assert util._parse_redis_checkpoint_key(key) == {"thread_id": part, "checkpoint_ns": part, "checkpoint_id": part}
        wkey = util._make_redis_checkpoint_writes_key(part, part, part, part, 3)
        assert util._parse_redis_checkpoint_writes_key(wkey)["task_id"] == part


def test_sync_threads_are_isolated_and_roundtrip():
    saver = RedisSaver(fakeredis.FakeRedis())
    for i, thread in enumerate(TRICKY_THREADS):
        saver.put(_cfg(thread), _cp(f"{i:03d}"), {"step": i}, {})
        saver.put_writes(_cfg(thread, cid=f"{i:03d}"), [("ch", thread)], f"task$*{i}")

    for i, thread in enumerate(TRICKY_THREADS):
        got = saver.get_tuple(_cfg(thread))
        assert got is not None, thread
        assert got.config["configurable"]["thread_id"] == thread
        assert got.metadata["step"] == i  # 다른 스레드의 체크포인트가 섞이지 않는다
        assert [v for _, _, v in got.pending_writes] == [thread]
        assert [c.metadata["step"] for c in saver.list(_cfg(thread))] == [i]

    # 쓰인 적 없는 스레드는 와일드카드로 해석되지 않고 비어 있어야 한다.
    for ghost in ["a*", "*", "a?c", "user[?]", "[a-z]bc", "ab[c]"]:
        if ghost in TRICKY_THREADS:
            continue
        assert saver.get_tuple(_cfg(ghost)) is None, ghost
        assert list(saver.list(_cfg(ghost))) == []

    # config=None 은 전체를 대상으로 하고 원래 thread_id가 복원된다.
    listed = {c.config["configurable"]["thread_id"] for c in saver.list(None)}
    assert listed == set(TRICKY_THREADS)


@pytest.mark.asyncio
async def test_async_threads_are_isolated_and_roundtrip():
    saver = AsyncRedisSaver(fakeredis.FakeAsyncRedis())
    for i, thread in enumerate(TRICKY_THREADS):
        await saver.aput(_cfg(thread), _cp(f"{i:03d}"), {"step": i}, {})
        await saver.aput_writes(_cfg(thread, cid=f"{i:03d}"), [("ch", thread)], "t")

    for i, thread in enumerate(TRICKY_THREADS):
        got = await saver.aget_tuple(_cfg(thread))
        assert got is not None and got.metadata["step"] == i, thread
        assert [v for _, _, v in got.pending_writes] == [thread]
    assert await saver.aget_tuple(_cfg("a*x")) is None
    assert [c async for c in saver.alist(_cfg("zz*"))] == []
    listed = {c.config["configurable"]["thread_id"] async for c in saver.alist(None)}
    assert listed == set(TRICKY_THREADS)
