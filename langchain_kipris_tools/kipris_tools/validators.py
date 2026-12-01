"""도구 입력 스키마용 검증기."""
import re


def normalize_application_number(value: str, *, allow_empty: bool = False) -> str:
    """출원번호의 공백/하이픈을 제거하고 13자리 숫자인지 검사한다. (10-2025-0010491 -> 1020250010491)"""
    cleaned = re.sub(r"[\s-]", "", value or "")
    if not cleaned and allow_empty:
        return ""
    if not re.fullmatch(r"[0-9]{13}", cleaned):  # str.isdigit() 은 전각 숫자(１０２…)도 허용하므로 쓰지 않는다
        raise ValueError("application_number must be 13 digits, e.g. 1020250010491 (hyphens allowed, no other characters)")
    return cleaned


def validation_error_message(error: Exception) -> str:
    """스키마 검증 실패를 LLM이 고칠 수 있는 메시지로 만든다.

    `handle_validation_error=True`는 상세 없이 "Tool input validation error"만 돌려주므로 사용하지 않는다.
    """
    errors = getattr(error, "errors", None)
    if not callable(errors):
        return f"Invalid tool input: {error}"
    details = "; ".join(
        f"{'.'.join(str(part) for part in item.get('loc', ())) or 'input'}: {item.get('msg', '')}" for item in errors()
    )
    return f"Invalid tool input: {details}"
