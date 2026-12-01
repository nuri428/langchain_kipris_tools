from langchain_kipris_tools.kipris_api.korean import PatentFreeSearchAPI
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field
import typing as t
from langchain_kipris_tools.kipris_tools.validators import validation_error_message
from langchain_kipris_tools.kipris_tools.notes import KOREAN_COMMON_NOTE, RATE_LIMIT_NOTE
from langchain_kipris_tools.kipris_api.korean.codes import LastValue, SortSpec
from langchain_kipris_tools.kipris_tools.output import to_tool_output

class PatentKeywordSearchArgs(BaseModel):   
    model_config = ConfigDict(extra="forbid")  # 알 수 없는 필드는 조용히 버리지 않고 오류로 LLM에 전달한다

    word: str = Field("", description="Search keyword (required). if this is empty, then i should ask user to input query.")
    patent: bool = Field(True, description="Include patents, default is True")
    utility: bool = Field(True, description="Include utility, default is True")
    lastvalue: LastValue = Field("", description="Patent registration status; (전체:공백입력, 공개:A, 취하:C, 소멸:F, 포기:G, 무효:I, 거절:J, 등록:R)")
    docs_start: int = Field(1, ge=1, description="Start index for documents, default is 1")
    docs_count: int = Field(10, ge=1, le=500, description="Number of documents to return, default is 10, range is 1-500")
    desc_sort: bool = Field(True, description="Sort in descending order, default is True")
    sort_spec: SortSpec = Field("AD", description="Field to sort by; default is 'AD'(PD-공고일자, AD-출원일자, GD-등록일자, OPD-공개일자, FD-국제출원일자, FOD-국제공개일자, RD-우선권주장일자)")


class PatentKeywordSearchTool(BaseTool):
    name:str = "korean_patent_keyword_search"
    description:str = "patent search by keyword, this tool is for korean patent search" + KOREAN_COMMON_NOTE + RATE_LIMIT_NOTE
    api:PatentFreeSearchAPI = Field(default_factory=PatentFreeSearchAPI)
    args_schema:t.Type[BaseModel] = PatentKeywordSearchArgs
    return_direct: bool = False
    response_format: t.Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True
    handle_validation_error: t.Union[bool, str, t.Callable[..., str]] = validation_error_message

    def _run(self, word:str="", patent:bool=True, utility:bool=True, lastvalue:str="", docs_start:int=1, docs_count:int=10, desc_sort:bool=True, sort_spec:str="AD")->t.Tuple[str, t.Any]:
        result = self.api.search(word, patent=patent, utility=utility, lastvalue=lastvalue, docs_start=docs_start, docs_count=docs_count, sort_spec=sort_spec, desc_sort=desc_sort)
        return to_tool_output(result)

