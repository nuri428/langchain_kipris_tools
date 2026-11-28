"""도구 출력 변환.

BaseTool이 DataFrame을 그대로 반환하면 LLM에는 str(DataFrame)이 전달되어 pandas 표시 폭 때문에
컬럼과 행이 `...`로 잘린다. 그래서 LLM에는 JSON 문자열(content)을 주고, 원본은 artifact로 보존한다.
(`tool.invoke(tool_call)`의 ToolMessage.artifact 로 DataFrame/dict를 그대로 받을 수 있다.)
"""
import json
import typing as t

import pandas as pd


def to_tool_output(data: t.Any) -> t.Tuple[str, t.Any]:
    """(LLM용 JSON 문자열, 원본 데이터)를 반환한다."""
    if isinstance(data, pd.DataFrame):
        content = data.to_json(orient="records", force_ascii=False)
    else:
        content = json.dumps(data, ensure_ascii=False, default=str)
    return content, data
