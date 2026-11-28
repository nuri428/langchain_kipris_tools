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
    _filter_keys,
    _load_writes,
    _make_redis_checkpoint_key,
    _make_redis_checkpoint_writes_key,
    _matches_filter,
    _parse_redis_checkpoint_data,
    _parse_redis_checkpoint_key,
    _parse_redis_checkpoint_writes_key,
)


class AsyncRedisSaver(BaseCheckpointSaver):
    """Async Redis 기반 checkpoint saver. (연결은 decode_responses=False 여야 한다)"""

    conn: AsyncRedis

    def __init__(self, conn: AsyncRedis):
        super().__init__()
        self.conn = conn

    @classmethod
    @asynccontextmanager
    async def from_conn_info(
        cls, *, host: str, port: int, db: int
    ) -> AsyncIterator["AsyncRedisSaver"]:
        conn = AsyncRedis(host=host, port=port, db=db)
        try:
            yield cls(conn)
        finally:
            await conn.aclose()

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

        data = _dump_checkpoint(self.serde, checkpoint, metadata, configurable.get("checkpoint_id"))
        await self.conn.hset(key, mapping=data)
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
        overwrite, items = _dump_writes(
            self.serde,
            configurable["thread_id"],
            configurable.get("checkpoint_ns", ""),
            configurable["checkpoint_id"],
            task_id,
            writes,
        )
        for key, data in items:
            if overwrite:
                await self.conn.hset(key, mapping=data)  # 기존 값을 덮어쓴다
            else:
                for field, value in data.items():  # 기존 값을 보존한다
                    await self.conn.hsetnx(key, field, value)

    async def aget_tuple(self, config: RunnableConfig) -> Optional[CheckpointTuple]:
        """config의 checkpoint_id(없으면 최신) 체크포인트를 반환한다."""
        configurable = config["configurable"]
        thread_id = configurable["thread_id"]
        checkpoint_id = get_checkpoint_id(config)
        checkpoint_ns = configurable.get("checkpoint_ns", "")

        checkpoint_key = await self._aget_checkpoint_key(thread_id, checkpoint_ns, checkpoint_id)
        if not checkpoint_key:
            return None

        checkpoint_data = await self.conn.hgetall(checkpoint_key)
        checkpoint_id = checkpoint_id or _parse_redis_checkpoint_key(checkpoint_key)["checkpoint_id"]
        pending_writes = await self._aload_pending_writes(thread_id, checkpoint_ns, checkpoint_id)
        return _parse_redis_checkpoint_data(
            self.serde, checkpoint_key, checkpoint_data, pending_writes=pending_writes
        )

    async def alist(
        self,
        config: Optional[RunnableConfig],
        *,
        filter: Optional[Dict[str, Any]] = None,
        before: Optional[RunnableConfig] = None,
        limit: Optional[int] = None,
    ) -> AsyncIterator[CheckpointTuple]:
        """체크포인트를 최신순으로 나열한다. config가 None이면 모든 thread를 대상으로 한다."""
        configurable = config["configurable"] if config else {}
        # config가 없으면 thread/ns 모두 와일드카드(None)로 전체를 대상으로 한다.
        thread_id = configurable.get("thread_id")
        checkpoint_ns = configurable.get("checkpoint_ns", "") if config else None
        pattern = _make_redis_checkpoint_key(thread_id, checkpoint_ns, None)

        count = 0
        for key in _filter_keys(await self.conn.keys(pattern), before, None):
            data = await self.conn.hgetall(key)
            if not (data and b"checkpoint" in data and b"metadata" in data):
                continue
            parsed = _parse_redis_checkpoint_key(key)
            pending_writes = await self._aload_pending_writes(
                parsed["thread_id"], parsed["checkpoint_ns"], parsed["checkpoint_id"]
            )
            item = _parse_redis_checkpoint_data(self.serde, key, data, pending_writes=pending_writes)
            if item is None or not _matches_filter(item.metadata, filter):
                continue
            yield item
            count += 1
            if limit and count >= limit:
                return

    async def _aload_pending_writes(
        self, thread_id: str, checkpoint_ns: str, checkpoint_id: str
    ) -> List[PendingWrite]:
        writes_key = _make_redis_checkpoint_writes_key(
            thread_id, checkpoint_ns, checkpoint_id, None, None
        )
        matching_keys = [_as_str(k) for k in await self.conn.keys(pattern=writes_key)]
        parsed = sorted(
            ((_parse_redis_checkpoint_writes_key(k), k) for k in matching_keys),
            key=lambda x: x[0]["idx"],
        )
        return _load_writes(
            self.serde,
            {(p["task_id"], p["idx"]): await self.conn.hgetall(k) for p, k in parsed},
        )

    async def _aget_checkpoint_key(
        self, thread_id: str, checkpoint_ns: str, checkpoint_id: Optional[str]
    ) -> Optional[str]:
        """체크포인트의 Redis 키를 결정한다. checkpoint_id가 없으면 최신 키를 쓴다."""
        if checkpoint_id:
            return _make_redis_checkpoint_key(thread_id, checkpoint_ns, checkpoint_id)

        keys = _filter_keys(
            await self.conn.keys(_make_redis_checkpoint_key(thread_id, checkpoint_ns, None)), None, 1
        )
        return keys[0] if keys else None
