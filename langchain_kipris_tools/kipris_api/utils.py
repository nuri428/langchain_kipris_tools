import typing as t
import datetime
import requests
import xmltodict
import traceback
from xml.parsers.expat import ExpatError
import json
import re
from logging import getLogger
logger = getLogger(__name__)

_KEY_PATTERN = re.compile(r"((?:accessKey|ServiceKey)=)[^&\s'\")]*", re.IGNORECASE)


def mask_api_key(text: str) -> str:
    """URL이나 예외 메시지 안의 API 키 값을 마스킹한다. (requests 예외는 전체 URL을 메시지에 담는다)"""
    return _KEY_PATTERN.sub(r"\1***", text)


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

def get_response(url: str) -> t.Dict:
    """_summary_
        url을 입력 받아서 해당 url에 대한 get 요청을 보내고, 결과를 json으로 반환함.
    Args:
        url (str): url 주소

    Returns:
        t.Any: url에 대한 get 요청 결과 json
    """

    response = None
    safe_url = url.split("?", 1)[0]  # 쿼리스트링에는 API 키가 포함되므로 로그에는 경로만 남긴다.
    try:
        key_str = datetime.datetime.strftime(datetime.datetime.now(), "%H:%M:%S")

        with requests.Session() as sess:
            response = sess.get(url, timeout=300)
            response.raise_for_status()
            response_text = response.text
        try:
            dict_type = xmltodict.parse(response_text)
        except ExpatError:
            logger.error("response is not xml [%s] response [%s]", safe_url, response_text[:100])
            return {}
        json_data = json.loads(json.dumps(dict_type))
        result_header = get_nested_key_value(json_data, "response.header", default_value="")
        logger.info("__kipris__:[%s]:[%s] :result header : [%s]",
                    key_str, safe_url, result_header)
        return json_data

    except requests.exceptions.Timeout as e:
        logger.error("timeout:[%s]", mask_api_key(str(e)))
        return {}
    except requests.exceptions.ConnectionError as e:
        logger.error("connection Error:[%s]", mask_api_key(str(e)))
        return {}
    except requests.exceptions.HTTPError as e:
        logger.error("http Error:[%s]", mask_api_key(str(e)))
        return {}
    except requests.exceptions.RequestException as e:
        logger.error("request Exception Error:[%s]", mask_api_key(str(e)))
        return {}
    except Exception as e:
        logger.error("Exception Error:[%s]", mask_api_key(str(e)))
        logger.error("url error [%s]", safe_url)
        logger.error("response status [%s]", getattr(response, "status_code", None))
        logger.error(mask_api_key(traceback.format_exc()))
        return {}
