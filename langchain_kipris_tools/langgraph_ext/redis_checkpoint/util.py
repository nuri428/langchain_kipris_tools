"""Redis checkpoint saver가 공통으로 쓰는 키/직렬화 유틸리티.

Redis 연결은 `decode_responses=False`(기본값)여야 한다. hash 필드 이름을 bytes로 읽기 때문이다.
"""
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union
from urllib.parse import quote, unquote

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    CheckpointTuple,
    get_checkpoint_id,
    PendingWrite,
)
from langgraph.checkpoint.serde.base import SerializerProtocol

REDIS_KEY_SEPARATOR = "$"

RedisKey = Union[str, bytes]


def _as_str(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


def _enc(part: Optional[str]) -> str:
    """키 구성 요소를 인코딩한다. None은 glob 와일드카드('*')를 뜻한다.

    구분자('$')와 glob 메타문자('* ? [ ] \\')가 사용자 입력(thread_id 등)에 섞여도 키 구조가
    깨지거나 다른 스레드의 키와 매칭되지 않도록 모든 구성 요소를 퍼센트 인코딩한다.
    """
    return "*" if part is None else quote(str(part), safe="")  # thread_id 등이 int 여도 동작 (공식 saver와 동일)


def _make_redis_checkpoint_key(
    thread_id: Optional[str], checkpoint_ns: Optional[str], checkpoint_id: Optional[str]
) -> str:
    """체크포인트 키. 인자가 None이면 해당 위치는 와일드카드가 된다 (KEYS 패턴용)."""
    return REDIS_KEY_SEPARATOR.join(
        ["checkpoint", _enc(thread_id), _enc(checkpoint_ns), _enc(checkpoint_id)]
    )


def _make_redis_checkpoint_writes_key(
    thread_id: Optional[str],
    checkpoint_ns: Optional[str],
    checkpoint_id: Optional[str],
    task_id: Optional[str],
    idx: Optional[int],
) -> str:
    parts = ["writes", _enc(thread_id), _enc(checkpoint_ns), _enc(checkpoint_id), _enc(task_id)]
    if idx is not None:
        parts.append(str(idx))
    return REDIS_KEY_SEPARATOR.join(parts)


def _parse_redis_checkpoint_key(redis_key: str) -> Dict[str, str]:
    namespace, thread_id, checkpoint_ns, checkpoint_id = redis_key.split(
        REDIS_KEY_SEPARATOR
    )
    if namespace != "checkpoint":
        raise ValueError("Expected checkpoint key to start with 'checkpoint'")

    return {
        "thread_id": unquote(thread_id),
        "checkpoint_ns": unquote(checkpoint_ns),
        "checkpoint_id": unquote(checkpoint_id),
    }


def _parse_redis_checkpoint_writes_key(redis_key: str) -> Dict[str, Any]:
    namespace, thread_id, checkpoint_ns, checkpoint_id, task_id, idx = redis_key.split(
        REDIS_KEY_SEPARATOR
    )
    if namespace != "writes":
        raise ValueError("Expected writes key to start with 'writes'")

    return {
        "thread_id": unquote(thread_id),
        "checkpoint_ns": unquote(checkpoint_ns),
        "checkpoint_id": unquote(checkpoint_id),
        "task_id": unquote(task_id),
        # 문자열로 정렬하면 "10" < "2" 가 되므로 정수로 변환한다.
        "idx": int(idx),
    }


def _make_redis_index_key(thread_id: Optional[str], checkpoint_ns: Optional[str]) -> str:
    """(thread, ns) 별 체크포인트 id 인덱스(sorted set) 키. None은 와일드카드(SCAN 패턴용)."""
    return REDIS_KEY_SEPARATOR.join(["index", _enc(thread_id), _enc(checkpoint_ns)])


def _parse_redis_index_key(redis_key: str) -> Tuple[str, str]:
    namespace, thread_id, checkpoint_ns = redis_key.split(REDIS_KEY_SEPARATOR)
    if namespace != "index":
        raise ValueError("Expected index key to start with 'index'")
    return unquote(thread_id), unquote(checkpoint_ns)


def _make_redis_writes_index_key(
    thread_id: Optional[str], checkpoint_ns: Optional[str], checkpoint_id: Optional[str]
) -> str:
    """체크포인트별 pending writes 키 목록(set)의 키. None은 와일드카드(SCAN 패턴용)."""
    return REDIS_KEY_SEPARATOR.join(
        ["windex", _enc(thread_id), _enc(checkpoint_ns), _enc(checkpoint_id)]
    )


def _owner_of_key(redis_key: str) -> Tuple[str, str, str]:
    """checkpoint$ / writes$ / windex$ 키가 속한 (thread_id, checkpoint_ns, checkpoint_id)."""
    parts = redis_key.split(REDIS_KEY_SEPARATOR)
    if parts[0] not in ("checkpoint", "writes", "windex") or len(parts) < 4:
        raise ValueError(f"Unexpected redis key kind: {parts[0]}")
    return unquote(parts[1]), unquote(parts[2]), unquote(parts[3])


def _id_range(before: Optional[RunnableConfig]) -> Tuple[str, str]:
    """ZREVRANGEBYLEX의 (max, min). before에 checkpoint_id가 있으면 그 id 미만만 포함한다. (없으면 무시)"""
    before_id = get_checkpoint_id(before) if before else None
    if before_id:
        return "(" + str(before_id), "-"
    return "+", "-"


def _ensure_bytes_connection(conn: Any) -> None:
    """decode_responses=True 연결은 hash 필드를 str로 돌려줘 역직렬화가 깨지므로 생성 시점에 거부한다."""
    kwargs = getattr(getattr(conn, "connection_pool", None), "connection_kwargs", {})
    if kwargs.get("decode_responses"):
        raise ValueError("Redis connection must use decode_responses=False")


def _dump_checkpoint(
    serde: SerializerProtocol,
    checkpoint: Mapping[str, Any],
    metadata: Mapping[str, Any],
    parent_checkpoint_id: Optional[str],
) -> Dict[Any, Any]:
    """Redis hash에 저장할 체크포인트 필드를 만든다."""
    type_, serialized_checkpoint = serde.dumps_typed(checkpoint)
    metadata_type, serialized_metadata = serde.dumps_typed(metadata)
    return {
        "checkpoint": serialized_checkpoint,
        "type": type_,
        "metadata": serialized_metadata,
        "metadata_type": metadata_type,
        "parent_checkpoint_id": parent_checkpoint_id or "",
    }


def _dump_writes(
    serde: SerializerProtocol,
    thread_id: str,
    checkpoint_ns: str,
    checkpoint_id: str,
    task_id: str,
    writes: Sequence[Tuple[str, Any]],
) -> Tuple[bool, List[Tuple[str, Dict[Any, Any]]]]:
    """(덮어쓰기 여부, [(redis key, hash 필드)])를 반환한다.

    모든 채널이 특수 채널(WRITES_IDX_MAP)이면 HSET으로 덮어쓰고, 그렇지 않으면 HSETNX로 기존 값을 보존한다.
    """
    overwrite = all(channel in WRITES_IDX_MAP for channel, _ in writes)
    items = []
    for idx, (channel, value) in enumerate(writes):
        key = _make_redis_checkpoint_writes_key(
            thread_id, checkpoint_ns, checkpoint_id, task_id, WRITES_IDX_MAP.get(channel, idx)
        )
        type_, serialized_value = serde.dumps_typed(value)
        items.append((key, {"channel": channel, "type": type_, "value": serialized_value}))
    return overwrite, items


def _load_writes(
    serde: SerializerProtocol, task_id_to_data: Mapping[Tuple[str, int], Mapping[Any, Any]]
) -> List[PendingWrite]:
    """Deserialize pending writes."""
    return [
        (
            task_id,
            data[b"channel"].decode(),
            serde.loads_typed((data[b"type"].decode(), data[b"value"])),
        )
        for (task_id, _), data in task_id_to_data.items()
    ]


def _matches_filter(metadata: Mapping[str, Any], filter: Optional[Mapping[str, Any]]) -> bool:
    return not filter or all(metadata.get(k) == v for k, v in filter.items())


def _parse_redis_checkpoint_data(
    serde: SerializerProtocol,
    key: str,
    data: Mapping[Any, Any],
    pending_writes: Optional[List[PendingWrite]] = None,
) -> Optional[CheckpointTuple]:
    """Parse checkpoint data retrieved from Redis."""
    if not data:
        return None

    parsed_key = _parse_redis_checkpoint_key(key)
    thread_id = parsed_key["thread_id"]
    checkpoint_ns = parsed_key["checkpoint_ns"]
    checkpoint_id = parsed_key["checkpoint_id"]
    config: RunnableConfig = {
        "configurable": {
            "thread_id": thread_id,
            "checkpoint_ns": checkpoint_ns,
            "checkpoint_id": checkpoint_id,
        }
    }

    checkpoint = serde.loads_typed((data[b"type"].decode(), data[b"checkpoint"]))
    metadata = serde.loads_typed((data[b"metadata_type"].decode(), data[b"metadata"]))
    parent_checkpoint_id = data.get(b"parent_checkpoint_id", b"").decode()
    parent_config: Optional[RunnableConfig] = (
        {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": parent_checkpoint_id,
            }
        }
        if parent_checkpoint_id
        else None
    )
    return CheckpointTuple(
        config=config,
        checkpoint=checkpoint,
        metadata=metadata,
        parent_config=parent_config,
        pending_writes=pending_writes,
    )
