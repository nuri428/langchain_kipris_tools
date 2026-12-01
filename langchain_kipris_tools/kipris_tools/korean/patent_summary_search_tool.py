from langchain_kipris_tools.kipris_api.korean import PatentSummarySearchAPI
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field, field_validator
import typing as t
from langchain_kipris_tools.kipris_tools.validators import validation_error_message
from langchain_kipris_tools.kipris_tools.validators import normalize_application_number
from langchain_kipris_tools.kipris_api.utils import KiprisInputError
from langchain_kipris_tools.kipris_tools.notes import APPLICATION_NUMBER_NOTE, RATE_LIMIT_NOTE
from langchain_kipris_tools.kipris_tools.output import to_tool_output

class PatentSummarySearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 알 수 없는 필드는 조용히 버리지 않고 오류로 LLM에 전달한다

    application_number: str = Field("", description="Application number")    

    @field_validator("application_number")
    @classmethod
    def _normalize_application_number(cls, value: str) -> str:
        return normalize_application_number(value, allow_empty=True)

class PatentSummarySearchTool(BaseTool):
    name:str = "korean_patent_summary_search"
    description:str = "patent summary search. you provide application number then it will return patent summary" + APPLICATION_NUMBER_NOTE + RATE_LIMIT_NOTE
    api:PatentSummarySearchAPI = Field(default_factory=PatentSummarySearchAPI)
    args_schema:t.Type[BaseModel] = PatentSummarySearchArgs
    return_direct: bool = False
    response_format: t.Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True
    handle_validation_error: t.Union[bool, str, t.Callable[..., str]] = validation_error_message
    
    def _run(self, application_number:str="")->t.Tuple[str, t.Any]:
        if not application_number:
            raise KiprisInputError("you must provide application_number")
            
        result = self.api.search(application_number=application_number)
        return to_tool_output(result)
