from langchain_kipris_tools.kipris_api.korean import PatentApplicationNumberSearchAPI
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field, field_validator
import typing as t
from langchain_kipris_tools.kipris_tools.validators import validation_error_message
from langchain_kipris_tools.kipris_tools.validators import normalize_application_number
from langchain_kipris_tools.kipris_tools.notes import APPLICATION_NUMBER_NOTE, KOREAN_COMMON_NOTE, RATE_LIMIT_NOTE
from langchain_kipris_tools.kipris_api.korean.codes import LastValue, SortSpec
from langchain_kipris_tools.kipris_tools.output import to_tool_output
class PatentApplicationNumberSearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 알 수 없는 필드는 조용히 버리지 않고 오류로 LLM에 전달한다

    application_number: str = Field(..., description="Application number, 13 digits (hyphens allowed)")

    @field_validator("application_number")
    @classmethod
    def _normalize_application_number(cls, value: str) -> str:
        return normalize_application_number(value, allow_empty=False)
    docs_start: int = Field(1, ge=1, description="Start index for documents, default is 1")
    docs_count: int = Field(10, ge=1, le=500, description="Number of documents to return, default is 10, range is 1-500")
    patent: bool = Field(True, description="Include patents, default is True")
    utility: bool = Field(True, description="Include utility models, default is True")
    lastvalue: LastValue = Field("", description="Patent registration status; leave empty for all, (A, C, F, G, I, J, R, or empty)")
    sort_spec: SortSpec = Field("AD", description="Field to sort by; default is 'AD'(PD-공고일자, AD-출원일자, GD-등록일자, OPD-공개일자, FD-국제출원일자, FOD-국제공개일자, RD-우선권주장일자)")
    desc_sort: bool = Field(True, description="Sort in descending order; default is True, when True, sort by descending order.it mean latest date first.")


class PatentApplicationNumberSearchTool(BaseTool):
    name:str = "korean_patent_application_number_search"
    description:str = "patent search by application number, this tool is for korean patent search" + APPLICATION_NUMBER_NOTE + KOREAN_COMMON_NOTE + RATE_LIMIT_NOTE
    api:PatentApplicationNumberSearchAPI = Field(default_factory=PatentApplicationNumberSearchAPI)
    args_schema:t.Type[BaseModel] = PatentApplicationNumberSearchArgs
    return_direct: bool = False
    response_format: t.Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True
    handle_validation_error: t.Union[bool, str, t.Callable[..., str]] = validation_error_message

    def _run(self, application_number:str, docs_start:int=1, docs_count:int=10, patent:bool=True, utility:bool=True, lastvalue:str="", sort_spec:str="AD", desc_sort:bool=True)->t.Tuple[str, t.Any]:
        result = self.api.search(application_number, docs_start, docs_count, patent, utility, lastvalue, sort_spec, desc_sort)
        return to_tool_output(result)
