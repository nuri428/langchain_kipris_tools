from langchain_kipris_tools.kipris_api.foreign import ForeignPatentInternationalApplicationNumberSearchAPI
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field
import typing as t
from langchain_kipris_tools.kipris_tools.validators import validation_error_message
from langchain_kipris_tools.kipris_api.utils import KiprisInputError
from langchain_kipris_tools.kipris_tools.notes import FOREIGN_FORMAT_NOTE, RATE_LIMIT_NOTE
from langchain_kipris_tools.kipris_tools.output import to_tool_output
from langchain_kipris_tools.kipris_api.foreign.code import CollectionValues, SortField, count_dict, sort_field_dict

class ForeignPatentInternationalApplicationNumberSearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 알 수 없는 필드는 조용히 버리지 않고 오류로 LLM에 전달한다

    international_application_number: str = Field("", description="international_application_number, it must be filled, ")
    current_page: t.Optional[int] = Field(1, ge=1, description="Current page number, starts at 1")
    sort_field: t.Optional[SortField] = Field("AD", description="Sort field: AD, PD, GD, OPD, FD, FOD, RD")
    sort_state: t.Optional[bool] = Field(True, description="Sort state")
    collection_values: t.Optional[CollectionValues] = Field("US", description="Collection values, default is US. other wise US, EP, WO, JP, PJ, CP, CN, TW, RU, CO, SE, ES, IL")
    
class ForeignPatentInternationalApplicationNumberSearchTool(BaseTool):
    name:str = "foreign_patent_international_application_number_search"
    description:str = "foreign patent search by international_application_number, this tool is for foreign(US, EP, WO, JP, PJ, CP, CN, TW, RU, CO, SE, ES, IL) patent search" + FOREIGN_FORMAT_NOTE + RATE_LIMIT_NOTE
    api:ForeignPatentInternationalApplicationNumberSearchAPI = Field(default_factory=ForeignPatentInternationalApplicationNumberSearchAPI)
    args_schema:t.Type[BaseModel] = ForeignPatentInternationalApplicationNumberSearchArgs
    return_direct: bool = False
    response_format: t.Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True
    handle_validation_error: t.Union[bool, str, t.Callable[..., str]] = validation_error_message

    def _run(self, international_application_number:str="", 
             current_page:int=1,
             sort_field:str='AD',
             sort_state:bool=True,
             collection_values:str='US',
             **kwargs)->t.Tuple[str, t.Any]:
        current_page = 1 if current_page is None else current_page
        sort_field = "AD" if sort_field is None else sort_field
        sort_state = True if sort_state is None else sort_state
        collection_values = "US" if collection_values is None else collection_values
        if not international_application_number:    
            raise KiprisInputError("international_application_number is required")
        if collection_values not in count_dict :
            raise KiprisInputError(f"collection_values must be in {count_dict.keys()}")
        if sort_field not in sort_field_dict :
            raise KiprisInputError(f"sort_field must be in {sort_field_dict.keys()}")
        result = self.api.search(international_application_number=international_application_number, 
                                 current_page=current_page, 
                                 sort_field=sort_field, 
                                 sort_state=sort_state,
                                 collection_values=collection_values, **kwargs)
        return to_tool_output(result)
