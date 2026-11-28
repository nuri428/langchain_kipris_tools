"""Redis checkpoint saver 테스트 (fakeredis 사용, 실제 Redis 불필요)."""
import pytest

pytest.importorskip("langgraph")
fakeredis = pytest.importorskip("fakeredis")

from langchain_kipris_tools.langgraph_ext.redis_checkpoint import AsyncRedisSaver, RedisSaver  # noqa: E402


def make_checkpoint(cid: str) -> dict:
    return {
        "v": 1,
        "id": cid,
        "ts": "2026-01-01T00:00:00+00:00",
        "channel_values": {"msg": "hello"},
        "channel_versions": {},
        "versions_seen": {},
        "updated_channels": None,
    }


def cfg(thread="t1", ns="", cid=None) -> dict:
    c = {"thread_id": thread, "checkpoint_ns": ns}
    if cid:
        c["checkpoint_id"] = cid
    return {"configurable": c}


@pytest.fixture
def saver():
    return RedisSaver(fakeredis.FakeRedis())


def put_three(saver):
    parent = None
    for i, cid in enumerate(["001", "002", "003"]):
        result = saver.put(cfg(cid=parent), make_checkpoint(cid), {"step": i, "source": "loop"}, {})
        parent = result["configurable"]["checkpoint_id"]


def test_put_and_get_roundtrip(saver):
    saved = saver.put(cfg(), make_checkpoint("001"), {"step": 1}, {})
    assert saved["configurable"]["checkpoint_id"] == "001"
    got = saver.get_tuple(cfg(cid="001"))
    assert got.checkpoint["channel_values"] == {"msg": "hello"}
    assert got.metadata["step"] == 1
    assert got.parent_config is None


def test_get_tuple_latest_and_parent(saver):
    put_three(saver)
    latest = saver.get_tuple(cfg())
    assert latest.config["configurable"]["checkpoint_id"] == "003"
    assert latest.parent_config["configurable"]["checkpoint_id"] == "002"
    assert saver.get_tuple(cfg(thread="missing")) is None
    assert saver.get_tuple(cfg(cid="999")) is None


def test_list_order_limit_before_filter(saver):
    put_three(saver)
    ids = lambda items: [i.config["configurable"]["checkpoint_id"] for i in items]  # noqa: E731
    assert ids(saver.list(cfg())) == ["003", "002", "001"]
    assert ids(saver.list(cfg(), limit=2)) == ["003", "002"]
    assert ids(saver.list(cfg(), before=cfg(cid="003"))) == ["002", "001"]
    assert ids(saver.list(cfg(), filter={"step": 1})) == ["002"]
    assert ids(saver.list(cfg(), filter={"step": 0}, limit=5)) == ["001"]


def test_list_without_config_spans_threads(saver):
    saver.put(cfg("a"), make_checkpoint("001"), {"step": 0}, {})
    saver.put(cfg("b"), make_checkpoint("002"), {"step": 0}, {})
    assert len(list(saver.list(None))) == 2


def test_put_writes_ordering_and_task_path(saver):
    saver.put(cfg(), make_checkpoint("001"), {"step": 0}, {})
    writes = [(f"ch{i}", i) for i in range(12)]  # 10 이상 idx에서 문자열 정렬 버그 방지
    saver.put_writes(cfg(cid="001"), writes, "task-1", "path")
    pending = saver.get_tuple(cfg(cid="001")).pending_writes
    assert [(c, v) for _, c, v in pending] == writes


def test_put_writes_does_not_overwrite_regular_channels(saver):
    saver.put(cfg(), make_checkpoint("001"), {"step": 0}, {})
    saver.put_writes(cfg(cid="001"), [("ch", "first")], "task-1")
    saver.put_writes(cfg(cid="001"), [("ch", "second")], "task-1")
    assert [v for _, _, v in saver.get_tuple(cfg(cid="001")).pending_writes] == ["first"]


def test_put_writes_overwrites_special_channels(saver):
    saver.put(cfg(), make_checkpoint("001"), {"step": 0}, {})
    saver.put_writes(cfg(cid="001"), [("__error__", "e1")], "task-1")
    saver.put_writes(cfg(cid="001"), [("__error__", "e2")], "task-1")
    assert [v for _, _, v in saver.get_tuple(cfg(cid="001")).pending_writes] == ["e2"]


# ---- async ----
@pytest.fixture
def asaver():
    return AsyncRedisSaver(fakeredis.FakeAsyncRedis())


@pytest.mark.asyncio
async def test_async_roundtrip_list_and_writes(asaver):
    parent = None
    for i, cid in enumerate(["001", "002", "003"]):
        r = await asaver.aput(cfg(cid=parent), make_checkpoint(cid), {"step": i}, {})
        parent = r["configurable"]["checkpoint_id"]
    await asaver.aput_writes(cfg(cid="003"), [(f"ch{i}", i) for i in range(11)], "t", "p")

    latest = await asaver.aget_tuple(cfg())
    assert latest.config["configurable"]["checkpoint_id"] == "003"
    assert [v for _, _, v in latest.pending_writes] == list(range(11))
    assert await asaver.aget_tuple(cfg(thread="none")) is None

    ids = [i.config["configurable"]["checkpoint_id"] async for i in asaver.alist(cfg(), limit=2)]
    assert ids == ["003", "002"]
    filtered = [i async for i in asaver.alist(cfg(), filter={"step": 0})]
    assert len(filtered) == 1
    assert len([i async for i in asaver.alist(None)]) == 3
