import os
import re
import typing as t
import urllib.parse
from langchain_kipris_tools.kipris_api.utils import get_response
from dotenv import load_dotenv
from stringcase import camelcase

import logging

# 라이브러리에서 logging.basicConfig()를 호출하면 사용자의 로깅 설정을 덮어쓰므로 호출하지 않는다.
logger = logging.getLogger(__name__)
load_dotenv()

_KEY_PATTERN = re.compile(r"((?:accessKey|ServiceKey)=)[^&]*", re.IGNORECASE)


def mask_api_key(url: str) -> str:
    """로그 출력용으로 URL 내 API 키 값을 마스킹한다."""
    return _KEY_PATTERN.sub(r"\1***", url)


class ABSKiprisAPI:
    def __init__(self, **kwargs):
        self.api_key = kwargs.get("api_key") or os.getenv("KIPRIS_API_KEY")
        if not self.api_key:
            raise ValueError("KIPRIS_API_KEY is not set you must set KIPRIS_API_KEY in .env file or pass api_key to constructor ")

    def common_call(self, api_url: str, api_key_field="accessKey", **params) -> t.Dict:
        """
        KIPRIS API 공통 호출 서비스

        KIPRIS는 엔드포인트별로 키 파라미터 이름이 다르다(accessKey / ServiceKey).
        그래서 api_key_field로 호출마다 지정하며, 키 이름은 camelCase 변환 대상이 아니다.

        파라미터 값은 여기서 일괄적으로 URL 인코딩한다. (호출하는 쪽에서 미리 인코딩하지 않는다)

        Args:
            api_url (str): API URL
            api_key_field (str): API 키 파라미터 이름
            **params: 쿼리 파라미터 (snake_case 이름은 camelCase로 변환됨)

        Returns:
            t.Dict: 응답 데이터
        """
        pairs = [
            f"{camelcase(k)}={urllib.parse.quote(str(v), safe='')}"
            for k, v in params.items()
            if v is not None and v != ""
        ]
        pairs.append(f"{api_key_field}={self.api_key}")
        full_url = f"{api_url}?{'&'.join(pairs)}"
        logger.info(mask_api_key(full_url))
        return get_response(full_url)
