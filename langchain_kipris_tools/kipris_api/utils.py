import typing as t
import datetime
import requests
import xmltodict
import traceback
from xml.parsers.expat import ExpatError
from langchain_core.tools import ToolException
import json
import logging
import re
from logging import getLogger
logger = getLogger(__name__)

_KEY_PATTERN = re.compile(r"((?:accessKey|ServiceKey)=)[^&\s'\")]*", re.IGNORECASE)


def mask_api_key(text: str) -> str:
    """URL이나 예외 메시지 안의 API 키 값을 마스킹한다. (requests 예외는 전체 URL을 메시지에 담는다)"""
    return _KEY_PATTERN.sub(r"\1***", text)


class _MaskApiKeyFilter(logging.Filter):
    """urllib3가 DEBUG 레벨에서 요청 URL(API 키 포함)을 그대로 기록하는 것을 막는다."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_api_key(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(mask_api_key(a) if isinstance(a, str) else a for a in record.args)
        return True


def _install_urllib3_log_mask() -> None:
    urllib3_logger = logging.getLogger("urllib3.connectionpool")
    if not any(isinstance(f, _MaskApiKeyFilter) for f in urllib3_logger.filters):
        urllib3_logger.addFilter(_MaskApiKeyFilter())


_install_urllib3_log_mask()


def get_nested_key_value(dictionary: t.Dict, nested_key: str, sep: str = ".", default_value=None) -> t.Any:
    """[get_nested_key_value]
        계층적 dict 객체에서 단계별 키를 입력하여 해당 키의 값을 가져옴.

    Args:
        nested_key ([str]): [계층적 키, 계측적 dict타입 에서 dict[A][B] 일 경우 A.B .-> sep 값 ]
        sep (str, optional): [계측정 키 구분자 ]. 기본값은 "."
        default_value ([None], optional): [계측적 키로 값 인출 실패시 넘길 기본 값]. 기본값은 None

    Returns:
        Any: [계층적 키를 통해 인출된 값, list, dict, str 혹은 None ]
    """

    if dictionary is None:
        return default_value

    try:
        current = dictionary
        for keys in nested_key.split(sep):
            if isinstance(current, dict) and keys in current:
                temp = current[keys]
                current = temp
            else:
                return default_value

        if current is None and default_value is not None:
            return default_value
        else:
            return current
    except (ValueError, TypeError) as e:
        logger.error("get_nested_key_value, %s %s value extract error", dictionary, nested_key)
        logger.error(e)
        return default_value

DEFAULT_TIMEOUT = 30  # seconds


class KiprisAPIError(ToolException):
    """KIPRIS API 호출 실패 (네트워크/HTTP/파싱/서비스 오류).

    ToolException이므로 도구에서 handle_tool_error=True 이면 에이전트가 죽지 않고
    오류 메시지가 LLM에게 전달된다. 메시지에는 API 키가 포함되지 않는다.
    """


_SUCCESS_CODES = ("", "00", "0")


def _check_service_header(json_data: t.Dict, safe_url: str) -> None:
    """응답 헤더가 실패를 알리면 예외를 올린다. (실서버 확인: 정상 resultCode=00, 키 오류=30, 필수 파라미터 누락=11)

    - openapi/rest 계열: header.resultCode / resultMsg (successYN 없음)
    - kipo-api 계열: header.successYN=N 과 resultCode / resultMsg
    "검색 결과 0건"은 resultCode=00 이므로 오류가 아니다.
    """
    header = get_nested_key_value(json_data, "response.header")
    if not isinstance(header, dict):
        return
    code = str(header.get("resultCode") or "").strip()
    failed = str(header.get("successYN", "")).upper() == "N" or code not in _SUCCESS_CODES
    if failed:
        message = header.get("resultMsg", "")
        raise KiprisAPIError(f"KIPRIS service error [{code}] {message} ({safe_url})")


def get_response(url: str, timeout: float = DEFAULT_TIMEOUT) -> t.Dict:
    """url에 GET 요청을 보내고 XML 응답을 dict로 반환한다.

    Args:
        url (str): 요청 URL (API 키 포함 가능)
        timeout (float): 타임아웃(초)

    Returns:
        t.Dict: 응답 dict

    Raises:
        KiprisAPIError: 네트워크 오류, HTTP 오류, XML이 아닌 응답, 서비스가 명시한 실패.
            "결과 없음"은 오류가 아니며 정상 응답으로 반환된다.
    """
    safe_url = url.split("?", 1)[0]  # 쿼리스트링에는 API 키가 포함되므로 경로만 남긴다.
    try:
        key_str = datetime.datetime.strftime(datetime.datetime.now(), "%H:%M:%S")

        with requests.Session() as sess:
            response = sess.get(url, timeout=timeout)
            response.raise_for_status()
            response_text = response.text
        try:
            dict_type = xmltodict.parse(response_text)
        except ExpatError:
            raise KiprisAPIError(
                f"response is not xml ({safe_url}) response: {mask_api_key(response_text[:100])}"
            ) from None
        json_data = json.loads(json.dumps(dict_type))
        result_header = get_nested_key_value(json_data, "response.header", default_value="")
        logger.info("__kipris__:[%s]:[%s] :result header : [%s]", key_str, safe_url, result_header)
        _check_service_header(json_data, safe_url)
        return json_data

    except KiprisAPIError:
        raise
    except requests.exceptions.RequestException as e:
        # requests 예외 메시지에는 전체 URL(API 키 포함)이 들어 있으므로 마스킹하고 원인 연쇄는 끊는다.
        message = f"{type(e).__name__}: {mask_api_key(str(e))}"
        logger.error("request error [%s]: %s", safe_url, message)
        raise KiprisAPIError(message) from None
    except Exception as e:
        message = f"{type(e).__name__}: {mask_api_key(str(e))}"
        logger.error("unexpected error [%s]: %s", safe_url, message)
        logger.debug(mask_api_key(traceback.format_exc()))
        raise KiprisAPIError(message) from None
