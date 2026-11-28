import typing as t

# 정렬 기준 (PD-공고일자, AD-출원일자, GD-등록일자, OPD-공개일자, FD-국제출원일자, FOD-국제공개일자, RD-우선권주장일자)
SortSpec = t.Literal["AD", "PD", "GD", "OPD", "FD", "FOD", "RD"]

# 등록 상태 (전체:공백, 공개:A, 취하:C, 소멸:F, 포기:G, 무효:I, 거절:J, 등록:R)
LastValue = t.Literal["", "A", "C", "F", "G", "I", "J", "R"]
