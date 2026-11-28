from langchain_kipris_tools.kipris_api.foreign import ForeignPatentApplicantSearchAPI
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field
import typing as t
from langchain_kipris_tools.kipris_tools.notes import FOREIGN_FORMAT_NOTE, RATE_LIMIT_NOTE
from langchain_kipris_tools.kipris_tools.output import to_tool_output
from langchain_kipris_tools.kipris_api.foreign.code import count_dict, sort_field_dict
from logging import getLogger

logger = getLogger(__name__)

class ForeignPatentApplicantSearchArgs(BaseModel):
    applicant: str = Field("", description="applicant, it must be filled, ")
    current_page: t.Optional[int] = Field(1, description="Current page number")
    sort_field: t.Optional[str] = Field("AD", description="Sort field")
    sort_state: t.Optional[bool] = Field(True, description="Sort state")
    collection_values: t.Optional[str] = Field("US", description="Collection values, default is US. other wise US, EP, WO, JP, PJ, CP, CN, TW, RU, CO, SE, ES, IL")
    
class ForeignPatentApplicantSearchTool(BaseTool):
    name:str = "foreign_patent_applicant_search"
    description:str = "foreign patent search by applicant, this tool is for foreign(US, EP, WO, JP, PJ, CP, CN, TW, RU, CO, SE, ES, IL) patent search" + FOREIGN_FORMAT_NOTE + RATE_LIMIT_NOTE
    api:ForeignPatentApplicantSearchAPI = Field(default_factory=ForeignPatentApplicantSearchAPI)
    args_schema:t.Type[BaseModel] = ForeignPatentApplicantSearchArgs
    return_direct: bool = False
    response_format: t.Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True

    def _run(self, applicant:str="", 
             current_page:int=1,
             sort_field:str='AD',
             sort_state:bool=True,
             collection_values:str='US',
             **kwargs)->t.Tuple[str, t.Any]:
        current_page = 1 if current_page is None else current_page
        sort_field = "AD" if sort_field is None else sort_field
        sort_state = True if sort_state is None else sort_state
        collection_values = "US" if collection_values is None else collection_values
        if not applicant:    
            raise ValueError("applicant is required")
        if collection_values not in count_dict :
            raise ValueError(f"collection_values must be in {count_dict.keys()}")
        if sort_field not in sort_field_dict :
            raise ValueError(f"sort_field must be in {sort_field_dict.keys()}")
        logger.info(f"applicant: {applicant}")
        
        result = self.api.search(applicant=applicant, 
                                 current_page=current_page, 
                                 sort_field=sort_field, 
                                 sort_state=sort_state,
                                 collection_values=collection_values, **kwargs)
        return to_tool_output(result)
