from langchain_kipris_tools.kipris_api.korean import PatentDetailSearchAPI
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field
import typing as t
from langchain_kipris_tools.kipris_tools.notes import APPLICATION_NUMBER_NOTE, RATE_LIMIT_NOTE
from langchain_kipris_tools.kipris_tools.output import to_tool_output

class PatentDetailSearchArgs(BaseModel):
    application_number: str = Field("", description="Application number")    

class PatentDetailSearchTool(BaseTool):
    name:str = "korean_patent_detail_search"
    description:str = "patent detail search. you provide application number then it will return patent detail" + APPLICATION_NUMBER_NOTE + RATE_LIMIT_NOTE
    api:PatentDetailSearchAPI = Field(default_factory=PatentDetailSearchAPI)
    args_schema:t.Type[BaseModel] = PatentDetailSearchArgs
    return_direct: bool = False
    response_format: t.Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True

    def _run(self, application_number:str="")->t.Tuple[str, t.Any]:
        if not application_number:
            raise ValueError("you must provide application_number")
            
        result = self.api.search(application_number=application_number)
        return to_tool_output(result)
