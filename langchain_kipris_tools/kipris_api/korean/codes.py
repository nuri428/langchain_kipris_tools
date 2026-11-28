import re
import typing as t
from langchain_kipris_tools.kipris_api.utils import KiprisInputError

# 정렬 기준 (PD-공고일자, AD-출원일자, GD-등록일자, OPD-공개일자, FD-국제출원일자, FOD-국제공개일자, RD-우선권주장일자)
SortSpec = t.Literal["AD", "PD", "GD", "OPD", "FD", "FOD", "RD"]

# 등록 상태 (전체:공백, 공개:A, 취하:C, 소멸:F, 포기:G, 무효:I, 거절:J, 등록:R)
LastValue = t.Literal["", "A", "C", "F", "G", "I", "J", "R"]

# ---- 자유검색(freeSearchInfo)/고급검색(getAdvancedSearch) 공통 검색 필드 (실서버 확인) ----
# 이전 버전에서 쓰던 이름 -> KIPRIS 서버가 실제로 받는 이름.
# 이전 이름은 고급검색에서는 INVALID_REQUEST_PARAMETER_ERROR, 자유검색에서는 오류 없이 무시되어 필터가 걸리지 않는다.
PARAM_ALIASES = {
    "abst_cont": "astrt_cont",
    "inventor": "inventors",
    "right_holder": "right_holer",
    "international_open_number": "internation_open_number",
    "international_open_date": "internation_open_date",
}

SEARCH_FIELDS = frozenset(
    {
        "invention_title", "astrt_cont", "claim_scope", "ipc_number",
        "application_number", "open_number", "register_number", "priority_application_number",
        "international_application_number", "internation_open_number",
        "application_date", "open_date", "publication_date", "register_date",
        "priority_application_date", "international_application_date", "internation_open_date",
        "applicant", "inventors", "agent", "right_holer",
    }
)  # fmt: skip


def _normalize_date(value: str) -> str:
    """'2025-01-23', '2025.01.23', '2025-01-01~2025-01-31' -> 'YYYYMMDD' / 'YYYYMMDD~YYYYMMDD'."""
    return "~".join(re.sub(r"[-./\s]", "", part) for part in value.split("~"))


def normalize_search_params(params: t.Mapping[str, t.Any]) -> t.Dict[str, t.Any]:
    """검색 필드 파라미터를 서버 형식으로 정규화한다.

    - 이전 이름을 서버 이름으로 변환
    - 알 수 없는 필드는 ValueError (자유검색은 알 수 없는 필드를 조용히 무시하므로 미리 막는다)
    - 문자열의 앞뒤 공백 제거 (공백이 붙은 번호는 서버가 거부한다)
    - *_date 필드는 YYYYMMDD 로 변환 (하이픈/점 형식은 서버가 거부한다)
    """
    normalized: t.Dict[str, t.Any] = {}
    for key, value in params.items():
        name = PARAM_ALIASES.get(key, key)
        if name not in SEARCH_FIELDS:
            raise KiprisInputError(f"unknown search field '{key}'. allowed: {sorted(SEARCH_FIELDS)}")
        if isinstance(value, str):
            value = value.strip()
            if name.endswith("_date"):
                value = _normalize_date(value)
        normalized[name] = value
    return normalized
