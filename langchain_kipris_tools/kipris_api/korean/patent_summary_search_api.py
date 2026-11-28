from langchain_kipris_tools.kipris_api.abs_class import ABSKiprisAPI
from langchain_kipris_tools.kipris_api.utils import get_nested_key_value, KiprisInputError
import typing as t
import pandas as pd
from logging import getLogger


logger = getLogger(__name__)

class PatentSummarySearchAPI(ABSKiprisAPI):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)        
        self.api_url = "http://plus.kipris.or.kr/kipo-api/kipi/patUtiModInfoSearchSevice/getBibliographySumryInfoSearch"

    def search(self, application_number:str, **kwargs)->pd.DataFrame:
        """_summary_

        Args:
            application_number (str): 출원번호
        Returns:
            pd.DataFrame: _description_
        """
        if not application_number:
            raise KiprisInputError("application_number is required")

        logger.info(f"application_number: {application_number}")        
        
        response = self.common_call(api_url=self.api_url,
                                  api_key_field="ServiceKey",
                                  application_number=application_number)
        patents = get_nested_key_value(response, "response.body.items.item")
        if patents is None:
            logger.info("patents is None")
            return pd.DataFrame()
        if isinstance(patents, t.Dict):
            patents = [patents]
        return pd.DataFrame(patents)