"""도구 설명(LLM이 읽는 description)에 덧붙이는 공통 안내문. 형식은 실서버 응답으로 확인한 값이다."""

RATE_LIMIT_NOTE = (
    " Rate limit: the KIPRIS Open API allows at most 100 calls per second (초당 100회 호출 제한),"
    " so avoid unnecessary or repeated calls."
)

# 국내 검색 도구 공통 (검색 결과 옵션)
KOREAN_COMMON_NOTE = (
    " lastvalue (registration status): empty=all, A=공개, C=취하, F=소멸, G=포기, I=무효, J=거절, R=등록."
    " sort_spec: AD=출원일, PD=공고일, GD=등록일, OPD=공개일, FD=국제출원일, FOD=국제공개일, RD=우선권주장일."
    " docs_start/page_no is a 1-based record offset, docs_count/num_of_rows is at most 500 per call."
)

# 필드 필터(날짜/번호/IPC)가 있는 도구(korean_patent_search)에만 붙인다.
KOREAN_FIELD_NOTE = (
    " Field formats: dates are YYYYMMDD (e.g. 20250123) or a range YYYYMMDD~YYYYMMDD (ISO dates like 2025-01-23 are converted)."
    " Application/open numbers are 13 digits (e.g. 1020250010491, hyphens allowed, no spaces)."
    " Registration numbers look like 1012345670000 (10-1234567-0000)."
    " IPC is like H01M or 'H01M 4/62'."
)

KOREAN_FORMAT_NOTE = KOREAN_FIELD_NOTE + KOREAN_COMMON_NOTE

APPLICATION_NUMBER_NOTE = (
    " application_number is 13 digits, e.g. 1020250010491 (hyphens allowed, no spaces)."
)

FOREIGN_FORMAT_NOTE = (
    " collection_values selects exactly one country: US, EP, WO, JP, PJ, CP, CN, TW, RU, CO, SE, ES, IL."
    " sort_field: AD, PD, GD, OPD, FD, FOD, RD. Use the number exactly as printed in search results"
    " (e.g. application number 06614438), and English keywords for free search."
)
