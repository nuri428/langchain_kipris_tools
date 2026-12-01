"""Redis checkpoint saver 관련 회귀 테스트 (langgraph/redis extra와 fakeredis 필요).

핵심 테스트(tests/test_review_fixes.py)가 extras 없이도 돌도록 분리했다.
"""
import pytest

pytest.importorskip("langgraph")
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

def test_redis_limit_zero_and_checkpoint_id_in_config():
    saver = RedisSaver(fakeredis.FakeRedis())
    for i, cid in enumerate(["001", "002", "003"]):
        saver.put(_cfg("t"), _cp(cid), {"step": i}, {})
    assert list(saver.list(_cfg("t"), limit=0)) == []
    only = list(saver.list(_cfg("t", cid="002")))
    assert [c.config["configurable"]["checkpoint_id"] for c in only] == ["002"]

def test_redis_never_uses_keys_command(monkeypatch):
    conn = fakeredis.FakeRedis()
    monkeypatch.setattr(type(conn), "keys", lambda *a, **k: (_ for _ in ()).throw(AssertionError("KEYS used")))
    saver = RedisSaver(conn)
    saver.put(_cfg("t"), _cp("001"), {"step": 0}, {})
    saver.put_writes(_cfg("t", cid="001"), [("c", 1)], "task")
    assert saver.get_tuple(_cfg("t")) is not None
    assert len(list(saver.list(_cfg("t")))) == 1
    assert len(list(saver.list(None))) == 1
    saver.delete_thread("t")

def test_redis_delete_thread_removes_everything():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn)
    for thread in ("t", "other"):
        saver.put(_cfg(thread), _cp("001"), {"step": 0}, {})
        saver.put(_cfg(thread, ns="child"), _cp("002"), {"step": 0}, {})
        saver.put_writes(_cfg(thread, cid="001"), [("c", 1)], "task")
    saver.delete_thread("t")
    assert saver.get_tuple(_cfg("t")) is None and saver.get_tuple(_cfg("t", ns="child")) is None
    assert all(b"$t$" not in k and not k.endswith(b"$t") for k in conn.keys("*"))
    assert saver.get_tuple(_cfg("other")) is not None  # 다른 스레드는 보존
    assert saver.get_tuple(_cfg("other", cid="001")).pending_writes

def test_redis_ttl_applies_to_all_keys_and_expired_is_skipped():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn, ttl=60)
    saver.put(_cfg("t"), _cp("001"), {"step": 0}, {})
    saver.put_writes(_cfg("t", cid="001"), [("c", 1)], "task")
    keys = conn.keys("*")
    assert keys and all(0 < conn.ttl(k) <= 60 for k in keys)
    conn.delete(b"checkpoint$t$$001")  # 체크포인트만 만료된 상황: 인덱스에 남은 id는 건너뛴다
    assert saver.get_tuple(_cfg("t")) is None and list(saver.list(_cfg("t"))) == []

def test_redis_rejects_decode_responses_connection():
    with pytest.raises(ValueError, match="decode_responses"):
        RedisSaver(fakeredis.FakeRedis(decode_responses=True))

def test_redis_hsetnx_group_is_atomic_and_preserves_first_value():
    saver = RedisSaver(fakeredis.FakeRedis())
    saver.put(_cfg("t"), _cp("001"), {"step": 0}, {})
    saver.put_writes(_cfg("t", cid="001"), [("c", "first")], "task")
    saver.put_writes(_cfg("t", cid="001"), [("c", "second")], "task")
    assert [v for _, _, v in saver.get_tuple(_cfg("t")).pending_writes] == ["first"]

@pytest.mark.asyncio
async def test_async_delete_thread_limit_and_no_keys():
    conn = fakeredis.FakeAsyncRedis()
    saver = AsyncRedisSaver(conn)
    for i, cid in enumerate(["001", "002"]):
        await saver.aput(_cfg("t"), _cp(cid), {"step": i}, {})
    await saver.aput_writes(_cfg("t", cid="002"), [("c", 1)], "task")
    assert [c async for c in saver.alist(_cfg("t"), limit=0)] == []
    assert [c.config["configurable"]["checkpoint_id"] async for c in saver.alist(_cfg("t"), before=_cfg("t", cid="002"))] == ["001"]
    await saver.adelete_thread("t")
    assert await saver.aget_tuple(_cfg("t")) is None
    assert await conn.keys("*") == []


# ================= 재리뷰 2회차 (5~9번) =================
def _ids(items):
    return [i.config["configurable"]["checkpoint_id"] for i in items]


def _put(saver, thread, cid, ns="", step=0):
    return saver.put(_cfg(thread, ns), _cp(cid), {"step": step}, {})


# ---- 5. str 이 아닌 thread_id ----
def test_non_string_thread_id_roundtrip():
    saver = RedisSaver(fakeredis.FakeRedis())
    _put(saver, 1, "001")
    assert saver.get_tuple(_cfg(1)).config["configurable"]["checkpoint_id"] == "001"
    assert saver.get_tuple(_cfg("1")) is not None  # str(1) == "1" (공식 saver와 동일)
    assert _ids(saver.list(_cfg(1))) == ["001"]


@pytest.mark.asyncio
async def test_async_non_string_thread_id_roundtrip():
    saver = AsyncRedisSaver(fakeredis.FakeAsyncRedis())
    await saver.aput(_cfg(7), _cp("001"), {"step": 0}, {})
    assert (await saver.aget_tuple(_cfg(7))).config["configurable"]["checkpoint_id"] == "001"


# ---- 6. checkpoint_ns 키가 없는 config 는 모든 ns 를 대상으로 ----
def test_list_without_ns_key_spans_all_namespaces():
    saver = RedisSaver(fakeredis.FakeRedis())
    _put(saver, "t", "001", ns="")
    _put(saver, "t", "002", ns="child:1")
    _put(saver, "other", "003", ns="")
    no_ns = {"configurable": {"thread_id": "t"}}
    assert _ids(saver.list(no_ns)) == ["002", "001"]
    assert _ids(saver.list(_cfg("t", ns=""))) == ["001"]  # ns 를 명시하면 정확히 그 ns
    assert _ids(saver.list(_cfg("t", ns="child:1"))) == ["002"]


@pytest.mark.asyncio
async def test_async_list_without_ns_key_spans_all_namespaces():
    saver = AsyncRedisSaver(fakeredis.FakeAsyncRedis())
    await saver.aput(_cfg("t", ""), _cp("001"), {"step": 0}, {})
    await saver.aput(_cfg("t", "child:1"), _cp("002"), {"step": 0}, {})
    assert _ids([c async for c in saver.alist({"configurable": {"thread_id": "t"}})]) == ["002", "001"]


# ---- 7. before 에 checkpoint_id 가 없으면 무시 ----
def test_before_without_checkpoint_id_is_ignored():
    saver = RedisSaver(fakeredis.FakeRedis())
    for i, cid in enumerate(["001", "002", "003"]):
        _put(saver, "t", cid, step=i)
    no_id = {"configurable": {"thread_id": "t", "checkpoint_ns": ""}}
    assert _ids(saver.list(_cfg("t"), before=no_id)) == ["003", "002", "001"]  # KeyError 없이 전체
    assert _ids(saver.list(_cfg("t"), before=_cfg("t", cid="003"))) == ["002", "001"]


# ---- 8. TTL 로 만료된 체크포인트는 인덱스에서 지연 정리 ----
def _expire(conn, thread, cid, ns=""):
    from langchain_kipris_tools.langgraph_ext.redis_checkpoint.util import _make_redis_checkpoint_key

    conn.delete(_make_redis_checkpoint_key(thread, ns, cid))  # TTL 만료와 같은 상태 (해시만 사라지고 인덱스 id가 남음)


def _index_size(conn, thread, ns=""):
    from langchain_kipris_tools.langgraph_ext.redis_checkpoint.util import _make_redis_index_key

    return conn.zcard(_make_redis_index_key(thread, ns))


def test_expired_latest_is_skipped_and_pruned_from_index():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn, ttl=60)
    for cid in ("001", "002", "003"):
        _put(saver, "t", cid)
    _expire(conn, "t", "003")
    assert _index_size(conn, "t") == 3
    latest = saver.get_tuple(_cfg("t"))
    assert latest.config["configurable"]["checkpoint_id"] == "002"  # 만료된 최신을 건너뜀
    assert _index_size(conn, "t") == 2  # 인덱스에서 정리됨


def test_all_expired_returns_none_and_empties_index():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn, ttl=60)
    for cid in ("001", "002"):
        _put(saver, "t", cid)
        _expire(conn, "t", cid)
    assert saver.get_tuple(_cfg("t")) is None
    assert _index_size(conn, "t") == 0


def test_list_prunes_expired_ids():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn, ttl=60)
    for cid in ("001", "002", "003"):
        _put(saver, "t", cid)
    _expire(conn, "t", "002")
    assert _ids(saver.list(_cfg("t"))) == ["003", "001"]
    assert _index_size(conn, "t") == 2


def test_expired_writes_are_removed_from_writes_index():
    from langchain_kipris_tools.langgraph_ext.redis_checkpoint.util import (
        _make_redis_checkpoint_writes_key,
        _make_redis_writes_index_key,
    )

    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn, ttl=60)
    _put(saver, "t", "001")
    saver.put_writes(_cfg("t", cid="001"), [("a", 1), ("b", 2)], "task")
    conn.delete(_make_redis_checkpoint_writes_key("t", "", "001", "task", 0))  # 첫 write 만료
    pending = saver.get_tuple(_cfg("t")).pending_writes
    assert [v for _, _, v in pending] == [2]
    assert conn.scard(_make_redis_writes_index_key("t", "", "001")) == 1


@pytest.mark.asyncio
async def test_async_expired_latest_is_skipped_and_pruned():
    conn = fakeredis.FakeAsyncRedis()
    saver = AsyncRedisSaver(conn, ttl=60)
    for cid in ("001", "002"):
        await saver.aput(_cfg("t"), _cp(cid), {"step": 0}, {})
    from langchain_kipris_tools.langgraph_ext.redis_checkpoint.util import (
        _make_redis_checkpoint_key,
        _make_redis_index_key,
    )

    await conn.delete(_make_redis_checkpoint_key("t", "", "002"))
    assert (await saver.aget_tuple(_cfg("t"))).config["configurable"]["checkpoint_id"] == "001"
    assert await conn.zcard(_make_redis_index_key("t", "")) == 1


# ---- 9. delete_thread 중 같은 스레드로 들어온 put 이 고아 키가 되지 않는다 ----
def test_delete_thread_keeps_checkpoint_put_concurrently():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn)
    _put(saver, "t", "001")
    _put(saver, "t", "002")

    original_zrange = conn.zrange
    injected = []

    def zrange_then_concurrent_put(*args, **kwargs):
        result = original_zrange(*args, **kwargs)
        if not injected:  # 읽기와 삭제 사이에 다른 클라이언트의 put 이 끼어든다
            injected.append(True)
            _put(saver, "t", "003")
        return result

    conn.zrange = zrange_then_concurrent_put
    saver.delete_thread("t")
    conn.zrange = original_zrange

    # 끼어든 체크포인트는 지워지지 않았고, 인덱스에서도 접근 가능하다 (고아 키 아님)
    assert _ids(saver.list(_cfg("t"))) == ["003"]
    assert saver.get_tuple(_cfg("t")).config["configurable"]["checkpoint_id"] == "003"
    assert saver.get_tuple(_cfg("t", cid="001")) is None
    orphan_free = {k.decode() for k in conn.keys("checkpoint$*")}
    assert len(orphan_free) == 1


def test_delete_thread_removes_everything_when_idle():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn)
    _put(saver, "t", "001")
    saver.put_writes(_cfg("t", cid="001"), [("a", 1)], "task")
    saver.delete_thread("t")
    assert conn.keys("*") == []  # 체크포인트, writes, 인덱스(zset/set) 모두 정리


@pytest.mark.asyncio
async def test_async_delete_thread_keeps_checkpoint_put_concurrently():
    conn = fakeredis.FakeAsyncRedis()
    saver = AsyncRedisSaver(conn)
    await saver.aput(_cfg("t"), _cp("001"), {"step": 0}, {})
    original = conn.zrange
    injected = []

    async def zrange_then_put(*args, **kwargs):
        result = await original(*args, **kwargs)
        if not injected:
            injected.append(True)
            await saver.aput(_cfg("t"), _cp("002"), {"step": 0}, {})
        return result

    conn.zrange = zrange_then_put
    await saver.adelete_thread("t")
    conn.zrange = original
    assert (await saver.aget_tuple(_cfg("t"))).config["configurable"]["checkpoint_id"] == "002"
    assert await saver.aget_tuple(_cfg("t", cid="001")) is None


# ================= 최종 재리뷰 (1번, 4번) =================
def test_explicit_id_lookup_does_not_prune_index_when_put_races():
    """명시 id 조회 중 같은 id 로 put 이 끼어도 방금 저장된 체크포인트를 인덱스에서 지우지 않는다."""
    server = fakeredis.FakeServer()  # 두 클라이언트가 같은 서버를 공유한다
    conn = fakeredis.FakeRedis(server=server)
    reader = RedisSaver(conn)
    writer = RedisSaver(fakeredis.FakeRedis(server=server))
    _put(reader, "t", "001")

    original_hgetall = conn.hgetall
    injected = []

    def hgetall_then_concurrent_put(key, *a, **k):
        result = original_hgetall(key, *a, **k)  # 아직 없는 id 를 읽는다 (빈 결과)
        if not injected and not result and b"002" in key.encode():
            injected.append(True)
            _put(writer, "t", "002")  # 읽기와 (구 구현의) ZREM 사이에 다른 클라이언트의 put
        return result

    conn.hgetall = hgetall_then_concurrent_put
    assert reader.get_tuple(_cfg("t", cid="002")) is None  # 이 시점에는 아직 없었다
    conn.hgetall = original_hgetall

    assert injected
    # 새로 저장된 체크포인트가 인덱스에서 사라지지 않았다 (이전 구현: 최신이 001 로 되돌아감)
    assert reader.get_tuple(_cfg("t")).config["configurable"]["checkpoint_id"] == "002"
    assert _ids(reader.list(_cfg("t"))) == ["002", "001"]


@pytest.mark.asyncio
async def test_async_explicit_id_lookup_does_not_prune_index():
    conn = fakeredis.FakeAsyncRedis()
    saver = AsyncRedisSaver(conn)
    await saver.aput(_cfg("t"), _cp("001"), {"step": 0}, {})
    original = conn.hgetall
    injected = []

    async def hgetall_then_put(key, *a, **k):
        result = await original(key, *a, **k)
        if not injected and not result and b"002" in key.encode():
            injected.append(True)
            await saver.aput(_cfg("t"), _cp("002"), {"step": 0}, {})
        return result

    conn.hgetall = hgetall_then_put
    assert await saver.aget_tuple(_cfg("t", cid="002")) is None
    conn.hgetall = original
    assert (await saver.aget_tuple(_cfg("t"))).config["configurable"]["checkpoint_id"] == "002"


def test_index_derived_lookup_still_prunes_expired_ids():
    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn, ttl=60)
    for cid in ("001", "002"):
        _put(saver, "t", cid)
    _expire(conn, "t", "002")
    assert saver.get_tuple(_cfg("t")).config["configurable"]["checkpoint_id"] == "001"
    assert _index_size(conn, "t") == 1  # 인덱스에서 읽은 id 는 계속 정리된다


def test_delete_thread_cleans_orphan_writes_without_touching_others():
    from langchain_kipris_tools.langgraph_ext.redis_checkpoint.util import _make_redis_index_key

    conn = fakeredis.FakeRedis()
    saver = RedisSaver(conn)
    _put(saver, "t", "001")
    _put(saver, "t", "002")
    saver.put_writes(_cfg("t", cid="001"), [("a", 1)], "task")
    saver.put_writes(_cfg("t", cid="002"), [("b", 2)], "task")
    _put(saver, "other", "001")
    saver.put_writes(_cfg("other", cid="001"), [("c", 3)], "task")
    # 001 이 인덱스에서만 빠진 상태 (TTL 만료 후 지연 정리된 것과 같다): 체크포인트/writes 키는 남아 있다
    conn.zrem(_make_redis_index_key("t", ""), "001")
    before = {k.decode() for k in conn.keys("*")}
    assert any("001" in k and k.startswith(("writes$t$", "windex$t$", "checkpoint$t$")) for k in before)

    saver.delete_thread("t")

    left = {k.decode() for k in conn.keys("*")}
    assert not [k for k in left if "$t$" in k or k.endswith("$t")], left  # t 의 키가 하나도 남지 않는다
    assert saver.get_tuple(_cfg("other")) is not None  # 다른 thread 는 보존
    assert [v for _, _, v in saver.get_tuple(_cfg("other", cid="001")).pending_writes] == [3]


@pytest.mark.asyncio
async def test_async_delete_thread_cleans_orphans():
    from langchain_kipris_tools.langgraph_ext.redis_checkpoint.util import _make_redis_index_key

    conn = fakeredis.FakeAsyncRedis()
    saver = AsyncRedisSaver(conn)
    await saver.aput(_cfg("t"), _cp("001"), {"step": 0}, {})
    await saver.aput_writes(_cfg("t", cid="001"), [("a", 1)], "task")
    await saver.aput(_cfg("other"), _cp("001"), {"step": 0}, {})
    await conn.zrem(_make_redis_index_key("t", ""), "001")
    await saver.adelete_thread("t")
    left = {k.decode() for k in await conn.keys("*")}
    assert not [k for k in left if "$t$" in k or k.endswith("$t")], left
    assert await saver.aget_tuple(_cfg("other")) is not None
