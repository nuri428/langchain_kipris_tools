import typing as t

count_dict = {
    "US": "미국",
    "EP": "유럽",
    "WO": "PCT",
    "JP": "일본",
    "PJ": "일본영문초록",
    "CP": "중국",
    "CN": "중국특허영문초록",
    "TW": "대만영문초록",
    "RU": "러시아",
    "CO": "콜롬비아",
    "SE": "스웨덴",
    "ES": "스페인",
    "IL": "이스라엘"
}
sort_field_dict = {
    "AD": "출원일자",
    "PD": "공고일자",
    "GD": "등록일자",
    "OPD": "공개일자",
    "FD": "국제출원일자",
    "FOD": "국제공개일자",
    "RD": "우선권주장일자"
}
# 도구 스키마용 Literal (위 dict의 키와 같아야 한다 - tests/test_formats_and_notes.py 에서 검증)
CollectionValues = t.Literal["US", "EP", "WO", "JP", "PJ", "CP", "CN", "TW", "RU", "CO", "SE", "ES", "IL"]
SortField = t.Literal["AD", "PD", "GD", "OPD", "FD", "FOD", "RD"]
