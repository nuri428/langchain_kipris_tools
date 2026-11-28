from langchain_kipris_tools.kipris_api.korean import PatentSearchAPI
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field
import typing as t
from langchain_kipris_tools.kipris_tools.notes import KOREAN_FORMAT_NOTE, RATE_LIMIT_NOTE
from langchain_kipris_tools.kipris_api.korean.codes import LastValue, SortSpec
from langchain_kipris_tools.kipris_tools.output import to_tool_output

class PatentSearchArgs(BaseModel):
    word: str = Field("", description="Search query, default is an empty string. this field can be empty")
    invention_title: t.Optional[str] = Field("", description="Invention title keyword")
    astrt_cont: t.Optional[str] = Field("", description="Abstract keyword")
    claim_scope: t.Optional[str] = Field("", description="Claim keyword")
    ipc_number: t.Optional[str] = Field("", description="IPC code, e.g. H01M or 'H01M 4/62'")
    application_number: t.Optional[str] = Field("", description="Application number, 13 digits e.g. 1020250010491 (hyphens ok, no spaces)")
    open_number: t.Optional[str] = Field("", description="Open (publication) number, 13 digits e.g. 1020250017736")
    register_number: t.Optional[str] = Field("", description="Registration number, e.g. 1012345670000 (10-1234567-0000)")
    priority_application_number: t.Optional[str] = Field("", description="Priority application number, e.g. 1020240010491")
    international_application_number: t.Optional[str] = Field("", description="International application number, e.g. PCT/KR2020/001234")
    internation_open_number: t.Optional[str] = Field("", description="International open number, e.g. WO2020123456")
    application_date: t.Optional[str] = Field("", description="Application date, YYYYMMDD or range YYYYMMDD~YYYYMMDD")
    open_date: t.Optional[str] = Field("", description="Open date, YYYYMMDD or range YYYYMMDD~YYYYMMDD")
    publication_date: t.Optional[str] = Field("", description="Publication (공고) date, YYYYMMDD or range YYYYMMDD~YYYYMMDD")
    register_date: t.Optional[str] = Field("", description="Registration date, YYYYMMDD or range YYYYMMDD~YYYYMMDD")
    priority_application_date: t.Optional[str] = Field("", description="Priority application date, YYYYMMDD or range YYYYMMDD~YYYYMMDD")
    international_application_date: t.Optional[str] = Field("", description="International application date, YYYYMMDD or range YYYYMMDD~YYYYMMDD")
    internation_open_date: t.Optional[str] = Field("", description="International open date, YYYYMMDD or range YYYYMMDD~YYYYMMDD")
    applicant: t.Optional[str] = Field("", description="Applicant name")
    inventors: t.Optional[str] = Field("", description="Inventor name")
    agent: t.Optional[str] = Field("", description="Agent name")
    right_holer: t.Optional[str] = Field("", description="Right holder name")
    patent: bool = Field(True, description="Include patents, default is True")
    utility: bool = Field(True, description="Include utility, default is True")
    lastvalue: t.Optional[LastValue] = Field("", description="Patent registration status; (전체:공백입력, 공개:A, 취하:C, 소멸:F, 포기:G, 무효:I, 거절:J, 등록:R)")
    page_no: int = Field(1, ge=1, description="Page number, default is 1")
    num_of_rows: int = Field(10, ge=1, le=500, description="Number of documents to return, default is 10")
    desc_sort: bool = Field(True, description="Sort in descending order, default is True")
    sort_spec: SortSpec = Field("AD", description="Field to sort by; default is 'AD'(PD-공고일자, AD-출원일자, GD-등록일자, OPD-공개일자, FD-국제출원일자, FOD-국제공개일자, RD-우선권주장일자)")


class PatentSearchTool(BaseTool):
    name:str = "korean_patent_search"
    description:str = "patent search many fields, this tool is for korean patent search" + KOREAN_FORMAT_NOTE + RATE_LIMIT_NOTE
    api:PatentSearchAPI = Field(default_factory=PatentSearchAPI)
    args_schema:t.Type[BaseModel] = PatentSearchArgs
    return_direct: bool = False
    response_format: t.Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True

    def _run(self, word:str="", patent:bool=True, utility:bool=True, lastvalue:str='', page_no:int=1, num_of_rows:int=10, desc_sort:bool=True, sort_spec:str='AD', **kwargs)->t.Tuple[str, t.Any]:
        # args_schema의 기본값("")이 항상 kwargs로 넘어오므로, 값이 있는 필드만 센다.
        kwargs = {k: v for k, v in kwargs.items() if v not in (None, "")}
        if not word and not kwargs:
            raise ValueError("you must provide word or other search fields")

        result = self.api.search(word=word, patent=patent, utility=utility, lastvalue=lastvalue, page_no=page_no, num_of_rows=num_of_rows, desc_sort=desc_sort, sort_spec=sort_spec, **kwargs)
        return to_tool_output(result)
