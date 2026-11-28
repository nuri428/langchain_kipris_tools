from importlib.metadata import PackageNotFoundError, version as _pkg_version

try:
    __version__ = _pkg_version("langchain-kipris-tools")
except PackageNotFoundError:  # 설치되지 않은 소스 체크아웃
    __version__ = "0.0.0+unknown"
from langchain_kipris_tools.kipris_tools import(
    # tool for korean patent search
    KoreanPatentApplicantSearchTool, 
    KoreanPatentKeywordSearchTool, 
    KoreanPatentSearchTool, 
    KoreanPatentRighterSearchTool, 
    KoreanPatentApplicationNumberSearchTool,
    KoreanPatentSummarySearchTool,
    KoreanPatentDetailSearchTool,
    # tool for foreign patent search
    ForeignPatentFreeSearchTool,
    ForeignPatentInternationalApplicationNumberSearchTool,
    ForeignPatentInternationalOpenNumberSearchTool,
    ForeignPatentApplicantSearchTool,
    ForeignPatentApplicationNumberSearchTool,
    
)       


import os
import typing as t
from langchain_core.tools import BaseTool

def _build_tool(tool_cls: t.Any, api_key: t.Optional[str]) -> BaseTool:
    """api_key가 지정되어 있으면 그 키를 쓰는 API 객체를 주입해 도구를 만든다."""
    if not api_key:
        default_tool: BaseTool = tool_cls()
        return default_tool
    api_cls: t.Any = tool_cls.model_fields["api"].annotation
    tool: BaseTool = tool_cls(api=api_cls(api_key=api_key))
    return tool


class LangChainKiprisKoreanTools:
    api_key: t.Optional[str] = None

    def set_api_key(self, api_key: str):    
        self.api_key = api_key
        os.environ['KIPRIS_API_KEY'] = api_key
    def get_tools(self) -> t.List[BaseTool]:
        tool_classes = [KoreanPatentApplicantSearchTool,
                     KoreanPatentKeywordSearchTool, 
                     KoreanPatentSearchTool, 
                     KoreanPatentRighterSearchTool, 
                     KoreanPatentApplicationNumberSearchTool,
                     KoreanPatentSummarySearchTool,
                     KoreanPatentDetailSearchTool]
        return [_build_tool(cls, self.api_key) for cls in tool_classes]

class LangChainKiprisForeignTools:
    api_key: t.Optional[str] = None
    def set_api_key(self, api_key: str):
        self.api_key = api_key
        os.environ['KIPRIS_API_KEY'] = api_key
    def get_tools(self) -> t.List[BaseTool]:
        tool_classes = [ForeignPatentFreeSearchTool,
                    ForeignPatentInternationalApplicationNumberSearchTool, ForeignPatentInternationalOpenNumberSearchTool, ForeignPatentApplicantSearchTool, ForeignPatentApplicationNumberSearchTool]
        return [_build_tool(cls, self.api_key) for cls in tool_classes]

class LangChainKiprisTools:
    api_key: t.Optional[str] = None
    def set_api_key(self, api_key: str):
        self.api_key = api_key
        os.environ['KIPRIS_API_KEY'] = api_key
    def get_tools(self) -> t.List[BaseTool]:
        tool_classes = [KoreanPatentApplicantSearchTool,
                     KoreanPatentKeywordSearchTool, 
                     KoreanPatentSearchTool, 
                     KoreanPatentRighterSearchTool, 
                     KoreanPatentApplicationNumberSearchTool,
                     KoreanPatentSummarySearchTool,
                     KoreanPatentDetailSearchTool,
                     ForeignPatentFreeSearchTool,
                     ForeignPatentInternationalApplicationNumberSearchTool,
                     ForeignPatentInternationalOpenNumberSearchTool,
                     ForeignPatentApplicantSearchTool,
                     ForeignPatentApplicationNumberSearchTool]
        return [_build_tool(cls, self.api_key) for cls in tool_classes]
