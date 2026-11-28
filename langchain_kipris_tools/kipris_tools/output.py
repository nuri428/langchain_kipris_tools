"""도구 출력 변환.

BaseTool이 DataFrame을 그대로 반환하면 LLM에는 str(DataFrame)이 전달되어 pandas 표시 폭 때문에
컬럼과 행이 `...`로 잘린다. 그래서 LLM에는 JSON 문자열(content)을 준다.

artifact도 content와 같은 JSON 값(list[dict] / dict)이다. DataFrame을 그대로 두면
ToolMessage가 그래프 상태에 들어갈 때 checkpointer(InMemorySaver/RedisSaver 등)가 직렬화하지 못해
(`Type is not msgpack serializable: ToolMessage`) 그래프가 중단된다.
DataFrame이 필요하면 `pd.DataFrame(message.artifact)` 로 변환하거나 `tool.api.search(...)`를 직접 호출한다.
"""
import json
import typing as t

import pandas as pd


def to_tool_output(data: t.Any) -> t.Tuple[str, t.Any]:
    """(LLM용 JSON 문자열, 같은 내용의 직렬화 가능한 JSON 값)을 반환한다."""
    if isinstance(data, pd.DataFrame):
        content = data.to_json(orient="records", force_ascii=False)
    else:
        content = json.dumps(data, ensure_ascii=False, default=str)
    return content, json.loads(content)
