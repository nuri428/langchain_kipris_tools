import os
import typing as t
import re
import urllib.parse
from langchain_kipris_tools.kipris_api.utils import get_response, mask_api_key  # noqa: F401
from dotenv import find_dotenv, load_dotenv

import logging

# 라이브러리에서 logging.basicConfig()를 호출하면 사용자의 로깅 설정을 덮어쓰므로 호출하지 않는다.
logger = logging.getLogger(__name__)


def camelcase(name: str) -> str:
    """snake_case 이름을 camelCase로 변환한다. (예: docs_start -> docsStart, rightHoler -> rightHoler)"""
    name = re.sub(r"^[\-_.]", "", str(name))
    if not name:
        return name
    return name[0].lower() + re.sub(r"[\-_.\s]([a-z])", lambda m: m.group(1).upper(), name[1:])


def encode_api_key(api_key: str) -> str:
    """API 키를 URL 안전하게 인코딩한다. 이미 인코딩된 키는 이중 인코딩하지 않는다."""
    return urllib.parse.quote(urllib.parse.unquote(api_key), safe="")


class ABSKiprisAPI:
    def __init__(self, **kwargs):
        # 호출한 파일 위치가 아니라 현재 작업 디렉터리부터 위로 .env를 찾는다. (설치된 패키지에서도 사용자 프로젝트의 .env를 읽는다)
        load_dotenv(find_dotenv(usecwd=True))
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
        stripped = {k: (v.strip() if isinstance(v, str) else v) for k, v in params.items()}  # 공백이 붙은 값은 서버가 거부한다
        pairs = [
            f"{camelcase(k)}={urllib.parse.quote(str(v), safe='')}"
            for k, v in stripped.items()
            if v is not None and v != ""
        ]
        pairs.append(f"{api_key_field}={encode_api_key(self.api_key)}")
        full_url = f"{api_url}?{'&'.join(pairs)}"
        logger.info(mask_api_key(full_url))
        return get_response(full_url)
