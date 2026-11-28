from langchain_kipris_tools.kipris_api.abs_class import ABSKiprisAPI
from langchain_kipris_tools.kipris_api.utils import get_nested_key_value
import typing as t
import pandas as pd
from logging import getLogger

logger = getLogger(__name__)

class PatentRighterSearchAPI(ABSKiprisAPI):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.api_url = "http://plus.kipris.or.kr/openapi/rest/patUtiModInfoSearchSevice/rightHolerSearchInfo"
    def search(self, rightHoler:str,
                               docs_start:int=1,
                               docs_count:int=10,
                               patent:bool=True,
                               utility:bool=True,
                               lastvalue:str="",
                               sort_spec:str="AD",
                               desc_sort:bool=False)->pd.DataFrame:
        logger.info(f"rightHoler: {rightHoler}")
        
        response = self.common_call(api_url=self.api_url, rightHoler=rightHoler,
                                    docs_start=str(docs_start),
                                    docs_count=str(docs_count),
                                    patent="true" if patent else "false",
                                    lastvalue=str(lastvalue),
                                    utility="true" if utility else "false",
                                    sort_spec=str(sort_spec),
                                    desc_sort= 'true' if desc_sort else 'false'
                                  )
        patents = get_nested_key_value(response, "response.body.items.PatentUtilityInfo")
        
        if patents is None:            
            logger.info("patents is None")
            return pd.DataFrame()
        if isinstance(patents, t.Dict):
            patents = [patents]
        return pd.DataFrame(patents)