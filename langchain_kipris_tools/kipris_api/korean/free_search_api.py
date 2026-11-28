from langchain_kipris_tools.kipris_api.abs_class import ABSKiprisAPI
from langchain_kipris_tools.kipris_api.korean.codes import normalize_search_params
from langchain_kipris_tools.kipris_api.utils import get_nested_key_value, KiprisInputError
import typing as t
import pandas as pd

import logging
logger = logging.getLogger(__name__)

COLUMN_RENAME = {
    "Applicant": "출원인",
    "ApplicationDate": "출원일",
    "ApplicationNumber": "출원번호",
    "Abstract": "발명의 개요",
    "InventionName": "발명의 제목",
    "InternationalpatentclassificationNumber": "IPC번호",
    "RegistrationStatus": "등록상태",
}

class PatentFreeSearchAPI(ABSKiprisAPI):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)        
        self.api_url = "http://plus.kipris.or.kr/openapi/rest/patUtiModInfoSearchSevice/freeSearchInfo"

    def search(self, word:str,
                patent:bool=True,
                utility:bool=True,
                lastvalue:str="",
                docs_start:int=1,
                docs_count:int=10,
                desc_sort:bool=True,
                sort_spec:str="AD",
                **kwargs)->pd.DataFrame:
        """_summary_

        Args:
            word (str): 자유검색 키워드             
            patent (bool, optional): 검색 결과에서 특허 포함 여부. Defaults to True.
            utility (bool, optional): 검색 결과에서 실용신안 포함 여부. Defaults to True.
            lastvalue (str, optional): 발명/특허의 상태 코드 검색 Defaults to "".
            docs_start (int, optional): 조회 시작 위치. Defaults to 1.
            docs_count (int, optional): 조회 건수. Defaults to 10.
            desc_sort (bool, optional): 내림차순 정렬(최신순). Defaults to True.
            sort_spec (str, optional): 정렬 기준. Defaults to "AD".
            **kwargs: 추가 키워드 인자
                invention_title (str, optional): 발명의 제목에서 검색시 키워드.
                astrt_cont (str, optional): 초록(발명의 개요)에서 검색시 키워드.
                claim_scope (str, optional): 청구범위에서 검색시 키워드.
                ipc_number (str, optional): IPC번호에서 검색 출원번호.
                application_number (str, optional): 출원번호에서 검색 출원번호.
                open_number (str, optional): 공개번호에서 검색 공개번호.
                register_number (str, optional): 등록번호에서 검색 등록번호.
                priority_application_number (str, optional): 우선출원번호에서 검색 우선출원번호.
                international_application_number (str, optional): 국제출원번호에서 검색 국제출원번호.
                internation_open_number (str, optional): 국제공개번호에서 검색 국제공개번호.
                application_date (str, optional): 출원일에서 검색 출원일.
                open_date (str, optional): 공개일에서 검색 공개일.
                publication_date (str, optional): 공고일에서 검색 공고일.
                register_date (str, optional): 등록일에서 검색 등록일.
                priority_application_date (str, optional): 우선출원일에서 검색
                international_application_date (str, optional): 국제출원일에서 검색
                internation_open_date (str, optional): 국제공개일에서 검색 국제공개일.
                applicant (str, optional): 출원인에서 검색
                inventors (str, optional): 발명자에서 검색
                agent (str, optional): 대리인에서 검색
                right_holer (str, optional): 권리취득인에서 검색
        Returns:
            pd.DataFrame: _description_
        """
        # api url https://plus.kipris.or.kr/portal/data/service/DBII_000000000000001/view.do?menuNo=200100&kppBCode=&kppMCode=&kppSCode=&subTab=SC001&entYn=N&clasKeyword=#soap_ADI_0000000000002944
        if not word or not word.strip():
            raise KiprisInputError("word is required")
        kwargs = normalize_search_params(kwargs)
        logger.info(f"word: {word}")
        response = self.common_call(api_url=self.api_url,
                                  api_key_field="accessKey",
                                  word=word,
                                  patent="true" if patent else "false",
                                  utility="true" if utility else "false",
                                  docs_start=docs_start,
                                  docs_count=docs_count,
                                  lastvalue=lastvalue,
                                  desc_sort="true" if desc_sort else "false",
                                  sort_spec=sort_spec,
                                  **kwargs)        
        patents = get_nested_key_value(response, "response.body.items.PatentUtilityInfo")
        
        if patents is None:
            logger.info("patents is None")
            return pd.DataFrame()
        if isinstance(patents, t.Dict):
            patents = [patents]
        patents = pd.DataFrame(patents)
        if "ApplicationNumber" in patents.columns:
            patents = patents.drop_duplicates(subset=["ApplicationNumber"])
        # 응답에 없는 컬럼이 있어도 KeyError가 나지 않도록 존재하는 컬럼만 선택한다.
        columns = [c for c in COLUMN_RENAME if c in patents.columns]
        return patents[columns].rename(columns=COLUMN_RENAME)
