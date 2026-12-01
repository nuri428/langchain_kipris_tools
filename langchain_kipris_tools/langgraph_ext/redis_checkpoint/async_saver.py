from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Tuple

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    PendingWrite,
    get_checkpoint_id,
)
from redis.asyncio import Redis as AsyncRedis

from .util import (
    _as_str,
    _dump_checkpoint,
    _dump_writes,
    _ensure_bytes_connection,
    _id_range,
    _load_writes,
    _make_redis_checkpoint_key,
    _make_redis_checkpoint_writes_key,
    _make_redis_index_key,
    _make_redis_writes_index_key,
    _matches_filter,
    _owner_of_key,
    _parse_redis_checkpoint_data,
    _parse_redis_checkpoint_writes_key,
    _parse_redis_index_key,
)


class AsyncRedisSaver(BaseCheckpointSaver):
    """Async Redis 기반 checkpoint saver.

    - 연결은 `decode_responses=False`(기본값)여야 한다.
    - (thread, ns)별 sorted set 인덱스로 최신/목록 조회를 하므로 `KEYS`로 전체 키스페이스를 훑지 않는다.
      (`config=None` 목록 조회와 `delete_thread`만 비블로킹 `SCAN`을 사용한다)
    - `ttl`(초)을 지정하면 저장하는 모든 키에 만료 시간을 설정한다.
    """

    conn: AsyncRedis

    def __init__(self, conn: AsyncRedis, *, ttl: Optional[int] = None):
        super().__init__()
        _ensure_bytes_connection(conn)
        self.conn = conn
        self.ttl = ttl

    @classmethod
    @asynccontextmanager
    async def from_conn_info(
        cls,
        *,
        host: str,
        port: int,
        db: int,
        password: Optional[str] = None,
        ssl: bool = False,
        ttl: Optional[int] = None,
    ) -> AsyncIterator["AsyncRedisSaver"]:
        conn = AsyncRedis(host=host, port=port, db=db, password=password, ssl=ssl)
        try:
            yield cls(conn, ttl=ttl)
        finally:
            await conn.aclose()

    def _expire(self, pipe: Any, *keys: str) -> None:
        if self.ttl:
            for key in keys:
                pipe.expire(key, self.ttl)

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        """체크포인트를 Redis에 저장하고 갱신된 config를 반환한다."""
        configurable = config["configurable"]
        thread_id = configurable["thread_id"]
        checkpoint_ns = configurable.get("checkpoint_ns", "")
        checkpoint_id = checkpoint["id"]
        key = _make_redis_checkpoint_key(thread_id, checkpoint_ns, checkpoint_id)
        index_key = _make_redis_index_key(thread_id, checkpoint_ns)

        data = _dump_checkpoint(self.serde, checkpoint, metadata, configurable.get("checkpoint_id"))
        pipe = self.conn.pipeline()  # MULTI/EXEC: 체크포인트와 인덱스를 함께 반영한다
        pipe.hset(key, mapping=data)
        pipe.zadd(index_key, {checkpoint_id: 0})
        self._expire(pipe, key, index_key)
        await pipe.execute()
        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": checkpoint_id,
            }
        }

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[Tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        """체크포인트에 연결된 중간 write를 저장한다."""
        configurable = config["configurable"]
        thread_id = configurable["thread_id"]
        checkpoint_ns = configurable.get("checkpoint_ns", "")
        checkpoint_id = configurable["checkpoint_id"]
        overwrite, items = _dump_writes(
            self.serde, thread_id, checkpoint_ns, checkpoint_id, task_id, writes
        )
        windex_key = _make_redis_writes_index_key(thread_id, checkpoint_ns, checkpoint_id)
        pipe = self.conn.pipeline()  # 모든 필드를 한 트랜잭션으로 반영 (hsetnx도 원자적으로 묶인다)
        for key, data in items:
            if overwrite:
                pipe.hset(key, mapping=data)  # 기존 값을 덮어쓴다
            else:
                for field, value in data.items():  # 기존 값을 보존한다
                    pipe.hsetnx(key, field, value)
            pipe.sadd(windex_key, key)
            self._expire(pipe, key)
        self._expire(pipe, windex_key)
        await pipe.execute()

    async def aget_tuple(self, config: RunnableConfig) -> Optional[CheckpointTuple]:
        """config의 checkpoint_id(없으면 최신) 체크포인트를 반환한다."""
        configurable = config["configurable"]
        thread_id = configurable["thread_id"]
        checkpoint_id = get_checkpoint_id(config)
        checkpoint_ns = configurable.get("checkpoint_ns", "")
        index_key = _make_redis_index_key(thread_id, checkpoint_ns)

        if checkpoint_id:
            # 호출자가 지정한 id 는 인덱스에서 읽은 것이 아니므로 정리하지 않는다. (조회 중 같은 id 로 put 이 들어와도 인덱스를 지우지 않는다)
            return await self._aload_tuple(thread_id, checkpoint_ns, checkpoint_id)
        while True:  # TTL로 만료된 최신 id는 인덱스에서 지우고 그 다음 최신으로 넘어간다
            latest = await self.conn.zrevrange(index_key, 0, 0)
            if not latest:
                return None
            item = await self._aload_tuple(thread_id, checkpoint_ns, _as_str(latest[0]), prune=True)
            if item is not None:
                return item

    async def _aload_tuple(
        self, thread_id: str, checkpoint_ns: str, checkpoint_id: str, *, prune: bool = False
    ) -> Optional[CheckpointTuple]:
        """체크포인트를 읽는다. prune=True 는 id 를 인덱스에서 읽은 경우에만 쓴다 (만료된 id 의 지연 정리)."""
        key = _make_redis_checkpoint_key(thread_id, checkpoint_ns, checkpoint_id)
        data = await self.conn.hgetall(key)
        if not data or b"checkpoint" not in data or b"metadata" not in data:
            # 인덱스에서 읽은 id 인데 해시가 없다 = TTL 만료. 인덱스에 id만 남아 계속 쌓이지 않도록 지연 정리한다.
            if prune:
                await self.conn.zrem(_make_redis_index_key(thread_id, checkpoint_ns), checkpoint_id)
            return None
        pending_writes = await self._aload_pending_writes(thread_id, checkpoint_ns, checkpoint_id)
        return _parse_redis_checkpoint_data(self.serde, key, data, pending_writes=pending_writes)

    async def _acandidates(
        self, config: Optional[RunnableConfig], before: Optional[RunnableConfig]
    ) -> List[Tuple[str, str, str]]:
        """(thread_id, checkpoint_ns, checkpoint_id) 후보를 checkpoint_id 내림차순(최신순)으로 반환한다."""
        configurable = config["configurable"] if config else {}
        thread_id = configurable.get("thread_id")
        # checkpoint_ns 키가 없으면 모든 ns를 대상으로 한다 (InMemorySaver와 동일). 있으면 정확히 그 ns만.
        checkpoint_ns = configurable.get("checkpoint_ns")

        if thread_id is not None and checkpoint_ns is not None:
            index_keys = [_make_redis_index_key(thread_id, checkpoint_ns)]
        else:
            pattern = _make_redis_index_key(thread_id, checkpoint_ns)
            index_keys = [_as_str(k) async for k in self.conn.scan_iter(match=pattern)]

        wanted = configurable.get("checkpoint_id")
        max_id, min_id = _id_range(before)
        found: List[Tuple[str, str, str]] = []
        for index_key in index_keys:
            thread, ns = _parse_redis_index_key(index_key)
            for cid in await self.conn.zrevrangebylex(index_key, max_id, min_id):
                cid = _as_str(cid)
                if wanted is None or cid == wanted:
                    found.append((thread, ns, cid))
        found.sort(key=lambda c: c[2], reverse=True)
        return found

    async def alist(
        self,
        config: Optional[RunnableConfig],
        *,
        filter: Optional[Dict[str, Any]] = None,
        before: Optional[RunnableConfig] = None,
        limit: Optional[int] = None,
    ) -> AsyncIterator[CheckpointTuple]:
        """체크포인트를 최신순으로 나열한다. config가 None이면 모든 thread를 대상으로 한다."""
        if limit is not None and limit <= 0:
            return
        # metadata 필터는 조회 후에 적용되므로, limit은 필터를 통과한 건수 기준으로 센다.
        count = 0
        for thread, ns, cid in await self._acandidates(config, before):
            item = await self._aload_tuple(thread, ns, cid, prune=True)
            if item is None or not _matches_filter(item.metadata, filter):
                continue
            yield item
            count += 1
            if limit is not None and count >= limit:
                return

    async def adelete_thread(self, thread_id: str) -> None:
        """thread의 모든 체크포인트, writes, 인덱스를 삭제한다.

        인덱스 키 전체를 지우지 않고 **읽은 멤버만** 제거한다. 읽기와 삭제 사이에 같은 스레드로 들어온 새 체크포인트는
        인덱스에 그대로 남으므로 고아 키가 생기지 않는다. (삭제 중인 체크포인트에 대한 동시 put_writes는 보장하지 않는다)
        """
        index_keys = [
            _as_str(k) async for k in self.conn.scan_iter(match=_make_redis_index_key(thread_id, None))
        ]
        for index_key in index_keys:
            thread, ns = _parse_redis_index_key(index_key)
            checkpoint_ids = [_as_str(c) for c in await self.conn.zrange(index_key, 0, -1)]
            if not checkpoint_ids:
                continue
            pipe = self.conn.pipeline()
            for cid in checkpoint_ids:
                windex_key = _make_redis_writes_index_key(thread, ns, cid)
                write_keys = [_as_str(k) for k in await self.conn.smembers(windex_key)]
                for write_key in write_keys:
                    pipe.delete(write_key)
                if write_keys:
                    pipe.srem(windex_key, *write_keys)
                pipe.delete(_make_redis_checkpoint_key(thread, ns, cid))
            pipe.zrem(index_key, *checkpoint_ids)
            await pipe.execute()
        await self._adelete_orphans(thread_id)

    async def _adelete_orphans(self, thread_id: str) -> None:
        """이 thread 의 키 중 **인덱스에 id 가 없는** 체크포인트/writes 를 정리한다.

        인덱스에 id 가 있는 키는 동시에 put 된 새 체크포인트일 수 있으므로 건드리지 않는다.
        (TTL 로 체크포인트가 먼저 만료되어 인덱스에서 정리된 뒤 남은 writes 등)
        """
        patterns = (
            _make_redis_checkpoint_key(thread_id, None, None),
            _make_redis_writes_index_key(thread_id, None, None),
            _make_redis_checkpoint_writes_key(thread_id, None, None, None, None),
        )
        for pattern in patterns:
            keys = [_as_str(k) async for k in self.conn.scan_iter(match=pattern)]
            for key in keys:
                thread, ns, cid = _owner_of_key(key)
                if await self.conn.zscore(_make_redis_index_key(thread, ns), cid) is None:
                    await self.conn.delete(key)

    async def _aload_pending_writes(
        self, thread_id: str, checkpoint_ns: str, checkpoint_id: str
    ) -> List[PendingWrite]:
        windex_key = _make_redis_writes_index_key(thread_id, checkpoint_ns, checkpoint_id)
        write_keys = [_as_str(k) for k in await self.conn.smembers(windex_key)]
        parsed = sorted(
            ((_parse_redis_checkpoint_writes_key(k), k) for k in write_keys),
            key=lambda x: (x[0]["task_id"], x[0]["idx"]),
        )
        loaded = {}
        expired = []
        for p, k in parsed:
            data = await self.conn.hgetall(k)
            if data:
                loaded[(p["task_id"], p["idx"])] = data
            else:
                expired.append(k)
        if expired:  # TTL로 만료된 write 키를 목록에서 정리한다
            await self.conn.srem(windex_key, *expired)
        return _load_writes(self.serde, loaded)
