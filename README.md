# langchain_kipris_tools

plus.kipris.or.kr 에서 제공하는 api_key를 이용하여 특허를 검색하는 langchain tool 구현체입니다.
api_key는 본인의 키를 사용해야 합니다.
가입은 [link](http://plus.kipris.or.kr/portal/main.do) 에서 가입 후 사용 가능합니다.

사용 예제

```python
import os
os.environ["KIPRIS_API_KEY"] = ''

from langchain_kipris_tools import LangChainKiprisKoreanTools
kipristools = LangChainKiprisKoreanTools()
tools = kipristools.get_tools()
```

제공하는 api 목록

| 순번 |국가| api 명칭                     | 설명                | 참조 url                                                                                                                                                                                 |
| ---- | ----|------------------------ | ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | 한국| patent_search_tool           | 특허 전체 검색      | [link](https://plus.kipris.or.kr/portal/popup/DBII_000000000000001/SC002/ADI_0000000000002944/apiDescriptionSearch.do)                                                                      |
| 2    | 한국| patent_keyword_search_tool   | 특허 키워드 검색    | [link](https://plus.kipris.or.kr/portal/popup/DBII_000000000000001/SC002/ADI_0000000000010162/apiDescriptionSearch.do)                                                                      |
| 3    | 한국| patent_applicant_search_tool | 특허 출원인 검색    | [link](https://plus.kipris.or.kr/portal/popup/DBII_000000000000001/SC002/ADI_0000000000015118/apiDescriptionSearch.do)                                                                      |
| 4    | 한국| patent_righter_search_tool   | 특허 권리자 검색    | [link](https://plus.kipris.or.kr/portal/data/service/DBII_000000000000001/view.do?menuNo=200100&kppBCode=&kppMCode=&kppSCode=&subTab=SC001&entYn=N&clasKeyword=#soap_ADI_0000000000015121)  |
| 5    | 한국| patent_number_search_tool    | 특허 출원 번호 검색 | [link](https://plus.kipris.or.kr/portal/data/service/DBII_000000000000001/view.do?menuNo=200100&kppBCode=&kppMCode=&kppSCode=&subTab=SC001&entYn=N&clasKeyword=#soap_ADI_0000000000010163)  |
| 6    | 한국| patent_detail_search_tool    | 특허 상세 검색 | [link](https://plus.kipris.or.kr/portal/popup/service/DBII_000000000000001/view.do#soap_ADI_0000000000002130)  |
| 7    | 해외| free_search    | 해외 특허 자유 검색 | [link](https://plus.kipris.or.kr/portal/popup/service/DBII_000000000000036/view.do#soap_ADI_0000000000001478)  |
| 8    | 해외| applicant_search_tool    | 해외 특허 출원인 검색 | [link](https://plus.kipris.or.kr/portal/popup/service/DBII_000000000000036/view.do#soap_ADI_0000000000001500)  |
| 9    | 해외| application_number_search_tool    | 해외 특허 출원 번호 검색 | [link](https://plus.kipris.or.kr/portal/popup/service/DBII_000000000000036/view.do#soap_ADI_0000000000001488)  |
| 10    | 해외| internationl_application_number_search_tool    | 해외 특허 국제 출원 번호 검색 | [link](https://plus.kipris.or.kr/portal/popup/service/DBII_000000000000036/view.do#soap_ADI_0000000000001503)  |
| 11   | 해외| internationl_open_number_search_tool    | 해외 특허 국제 공개 번호 검색 | [link](https://plus.kipris.or.kr/portal/popup/service/DBII_000000000000036/view.do#soap_ADI_0000000000001492)  |

- 해외 특허는 권리자 검색이 kipris에서 제공하지 않습니다. 
- 해외 특허 국가 코드 
```python
country_code_dict = {
    "US": "미국",
    "EP": "유럽",
    "WO": "PCT",
    "JP": "일본",
    "PJ": "일본영문초록",
    "CP": "중국",
    "CN": "중국특허영문초록",
    "TW": "대만영문초록",
    "RU": "러시아",
    "CO": "콜롬비아",
    "SE": "스웨덴",
    "ES": "스페인",
    "IL": "이스라엘"}
```

# 사용 안내

## API 키 설정

프로젝트 루트(실행하는 디렉터리)의 `.env` 파일이나 환경변수에 **대문자** `KIPRIS_API_KEY`를 설정합니다.
`.env`는 현재 작업 디렉터리부터 상위로 찾습니다.

```
KIPRIS_API_KEY=발급받은키
```

- 도구를 만들 때 키를 읽으므로 `import`만으로는 키가 필요하지 않습니다.
- 키가 서로 다른 도구 모음이 필요하면 `set_api_key()`를 인스턴스마다 호출하세요. `get_tools()`가 그 키를 도구에 직접 전달합니다.

```python
from langchain_kipris_tools import LangChainKiprisKoreanTools

tools = LangChainKiprisKoreanTools()
tools.set_api_key("발급받은키")   # 이 인스턴스가 만드는 도구에만 적용
kipris_tools = tools.get_tools()
```

## 도구 이름

한국: `korean_patent_keyword_search`, `korean_patent_search`, `korean_patent_applicant_search`, `korean_patent_righter_search`,
`korean_patent_application_number_search`, `korean_patent_summary_search`, `korean_patent_detail_search`

해외: `foreign_patent_free_search`, `foreign_patent_applicant_search`, `foreign_patent_application_number_search`,
`foreign_patent_international_application_number_search`, `foreign_patent_international_open_number_search`

## 반환 형식

도구는 LLM이 읽는 **JSON 문자열**(`ToolMessage.content`)을 반환하고, 같은 내용을 파이썬 값(`list[dict]`, 상세 검색은 `dict`)으로 `ToolMessage.artifact`에 담습니다.

- `DataFrame`을 그대로 반환하면 pandas 표시 폭 때문에 컬럼과 행이 `...`로 잘려 LLM에 전달됩니다.
- artifact도 `DataFrame`이 아니라 순수 JSON 값입니다. `DataFrame`을 담으면 `ToolMessage`가 그래프 상태에 들어갈 때 checkpointer(`InMemorySaver`, `RedisSaver` 등)가 직렬화하지 못해 그래프가 중단됩니다.

```python
msg = tool.invoke({"name": tool.name, "args": {"word": "이차전지"}, "id": "1", "type": "tool_call"})
rows = json.loads(msg.content)   # LLM에 전달되는 내용
records = msg.artifact           # 같은 내용의 list[dict]
df = pd.DataFrame(records)       # DataFrame이 필요하면 변환
```

`DataFrame`을 직접 받으려면 `tool.api.search(...)`를 호출하세요.

## 오류 처리

- API 오류(잘못된 키, 잘못된 파라미터, 네트워크/HTTP 오류 등)는 `KiprisAPIError`, 잘못된 입력(필수 값 누락, 알 수 없는 필드 등)은 `KiprisInputError`(`ToolException`이면서 `ValueError`)로 발생합니다. **결과가 0건인 것은 오류가 아닙니다.**
- 도구는 두 오류와 스키마 검증 오류(범위, 코드값, 출원번호 형식, 알 수 없는 필드)를 예외로 던지지 않고 **무엇을 고쳐야 하는지 알려 주는 메시지**를 LLM에 전달하므로 에이전트가 중단되지 않습니다. (`ToolMessage.status == "error"`)
- 서비스 오류 코드는 응답의 `resultCode`로 판정합니다. (`00` 정상, `30` 키 오류, `10` 잘못된 파라미터, `11` 필수 파라미터 누락)
- 오류 메시지와 로그에는 API 키가 포함되지 않습니다. (`urllib3` DEBUG 로그 포함)

## 입력 형식 (KIPRIS 서버 기준)

| 항목 | 형식 |
| --- | --- |
| 날짜 | `YYYYMMDD` 또는 범위 `YYYYMMDD~YYYYMMDD` (`2025-01-23`, `2025.01.23`은 자동 변환) |
| 출원번호, 공개번호 | 13자리 (예: `1020250010491`). 출원번호 도구는 `10-2025-0010491`처럼 하이픈/공백이 있어도 자동 정리 |
| 등록번호 | 예: `1012345670000` (10-1234567-0000) |
| IPC | `H01M`, `H01M 4/62` |
| 등록 상태 `lastvalue` | 공백=전체, A=공개, C=취하, F=소멸, G=포기, I=무효, J=거절, R=등록 |
| 정렬 `sort_spec` | AD=출원일, PD=공고일, GD=등록일, OPD=공개일, FD=국제출원일, FOD=국제공개일, RD=우선권주장일 |
| 건수 | 한 번에 최대 500건 (`docs_count`, `num_of_rows`) |
| 시작 위치 `docs_start` | 페이지 번호가 아니라 1부터 시작하는 레코드 위치 |

- 문자열 값의 앞뒤 공백은 자동으로 제거됩니다. (서버는 공백이 붙은 번호를 거부합니다)
- **호출 제한: 초당 100회.** 도구 설명에도 안내되어 있으며, 클라이언트에서 강제하지는 않습니다.

## 키워드 검색 / 전체 검색의 필터 필드

`korean_patent_search`(고급검색)와 키워드 검색(자유검색) API는 같은 21개 필드를 필터로 받습니다.
서버는 이름이 틀리면 고급검색에서는 오류를 내고, 자유검색에서는 **오류 없이 무시**합니다. 이 라이브러리는 알 수 없는 필드를 오류로 알려 줍니다. (`korean_patent_search` 도구는 예전 이름을 자동 변환하고, 알 수 없는 필드는 거부합니다)

| 구분 | 필드 |
| --- | --- |
| 텍스트 | `invention_title`, `astrt_cont`(초록), `claim_scope`(청구범위), `applicant`, `inventors`, `agent`, `right_holer`(권리자) |
| 분류 | `ipc_number` |
| 번호 | `application_number`, `open_number`, `register_number`, `priority_application_number`, `international_application_number`, `internation_open_number` |
| 날짜 | `application_date`, `open_date`, `publication_date`, `register_date`, `priority_application_date`, `international_application_date`, `internation_open_date` |

이전 버전에서 쓰던 이름은 자동 변환됩니다: `abst_cont`→`astrt_cont`, `inventor`→`inventors`, `right_holder`→`right_holer`,
`international_open_number`→`internation_open_number`, `international_open_date`→`internation_open_date`.

## 테스트

```bash
uv run pytest            # 단위 테스트 (네트워크 불필요, 실서버 테스트 제외)
uv run pytest -m live    # 실제 KIPRIS 서버 호출 (.env 또는 환경변수에 KIPRIS_API_KEY 필요, 없으면 skip)
```

# Example 한국 특허 

```python
import os

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

# 본인의 kipris api key가 KIPRIS_API_KEY 환경변수에 저장되어 있어야 합니다.
# os.environ["KIPRIS_API_KEY"]='사용자 발급 api key'
from langchain_openai import ChatOpenAI
from langchain_kipris_tools import LangChainKiprisKoreanTools


load_dotenv()
tool_class = LangChainKiprisKoreanTools()
kipris_tools = tool_class.get_tools()
llm = ChatOpenAI(model="gpt-4o-mini")

def call_with_tool(query, tools):
    from datetime import datetime as dt
    start = dt.now()

    llm_with_tools = llm.bind_tools(tools)
    chain = llm_with_tools 
    messages = [HumanMessage(query)]
    ai_msg = chain.invoke(messages)
    messages.append(ai_msg)

    for tool_call in ai_msg.tool_calls:
        selected_tool = {tool.name: tool for tool in tools}[tool_call["name"]]
        tool_msg = selected_tool.invoke(tool_call)
        print(f'call {selected_tool.name}')
        print(tool_call)
        messages.append(tool_msg)
    result = llm_with_tools.invoke(messages).content
    duration = dt.now() - start
    print(f'duration:{duration}')
    return result

result = call_with_tool("최신 특허중 현대자동차 특허 10개를 표시해줘, 표시항목에 출원인도 포함해서 보여줘", kipris_tools)
```


# Example 해외 특허 
- 해외 특허 검색시 나라를 지정하지 않으면 기본적으로 미국으로 검색 합니다. 

```python
import os

from dotenv import load_dotenv
load_dotenv()
import traceback
# 본인의 kipris api key가 KIPRIS_API_KEY 환경변수에 저장되어 있어야 합니다.
# os.environ["KIPRIS_API_KEY"]='사용자 발급 api key'
from langchain_core.messages import HumanMessage
from langchain_core.output_parsers import PydanticToolsParser
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field
from langchain_core.messages import ToolMessage
from langchain_kipris_tools import LangChainKiprisForeignTools

tool_class = LangChainKiprisForeignTools()
kipris_tools = tool_class.get_tools()
llm = ChatOpenAI(model="gpt-4o-mini")

def call_with_tool(query, tools):   
    from datetime import datetime as dt
    start = dt.now()

    llm_with_tools = llm.bind_tools(tools)
    messages = [HumanMessage(content=query)]
    ai_msg = llm_with_tools.invoke(messages)
    
    # tool_calls가 있는 경우에만 처리
    # 아래 코드는 cursor 에서 작성된 코드입니다. 
    # 원본 코드는 example/example_foreign.py 에 있습니다. 
    # 생각보다 cursor가 삽질을 꽤 합니다. ㅡㅡ;
    if hasattr(ai_msg, 'tool_calls') and ai_msg.tool_calls:
        # 먼저 assistant 메시지 추가
        messages.append(ai_msg)
        
        # 각 tool 호출에 대한 응답 처리
        for tool_call in ai_msg.tool_calls:
            tool_name = tool_call['name']
            print(f"tool_name: {tool_name}")
            try:
                tools_dict = {tool.name.lower(): tool for tool in tools}
                tool_name = tool_call['name'].lower()
                
                if tool_name not in tools_dict:
                    print(f"경고: '{tool_name}' 도구를 찾을 수 없습니다.")
                    # 도구를 찾을 수 없는 경우에도 빈 응답 추가
                    messages.append(ToolMessage(
                        tool_call_id=tool_call['id'],
                        content="도구를 찾을 수 없습니다.",
                        name=tool_name
                    ))
                    continue
                
                selected_tool = tools_dict[tool_name]
                print(f"selected_tool: {selected_tool}")
                tool_result = selected_tool.invoke(tool_call)
                
                # 반드시 각 tool_call에 대한 응답 추가
                messages.append(ToolMessage(
                    tool_call_id=tool_call['id'],
                    content=str(tool_result),
                    name=tool_name
                ))
                
            except Exception as e:
                print(f"도구 실행 중 오류 발생: {str(e)}")
                print(traceback.format_exc())
                # 오류 발생시에도 응답 추가
                messages.append(ToolMessage(
                    tool_call_id=tool_call['id'],
                    content=f"오류 발생: {str(e)}",
                    name=tool_name
                ))
        
        # 모든 tool 응답을 처리한 후 최종 응답 생성
        final_response = llm_with_tools.invoke(messages)
        duration = dt.now() - start
        print(f'duration:{duration}')
        return final_response.content
    
    duration = dt.now() - start
    print(f'duration:{duration}')
    return ai_msg.content

result = call_with_tool("최신 특허중 현대자동차 특허 10개를 표시해줘, 표시항목에 출원인도 포함해서 보여줘", kipris_tools)
# 위와 같이 검색하게 되면 해외 특허 검색시 사용자의 키워드를 영문으로 바꿔서 검색하는데 가끔씩 영문 전환이 제대로 안되서 
# 검색이 안되는 경우가 있습니다. 
# 해외 특허 검색 tool 사용시에는 LLM을 통해 검색하고자 하는 국가의 키워드로 바꾸거나 영문으로 바꾸는것을 추천 합니다. 

print(result)
```
동작 결과 
![image](assets/foreign_patent_search.png)


Streamlit 예제 
![image](assets/useage.png)

변경 내역 

- 2026-12-02 (v0.1.1)
    - Redis checkpoint saver: `checkpoint_id`를 직접 지정해 조회할 때 인덱스를 정리하지 않도록 수정 (조회 중 같은 id로 `put`이 끼면 방금 저장된 체크포인트가 인덱스에서 지워지던 경쟁 상태), `delete_thread`가 인덱스에 id가 없는 고아 `checkpoint`/`writes` 키까지 정리
    - 응답 루트가 `response`가 아닌 XML(점검 페이지, 알 수 없는 오류 문서, 빈 `OpenAPI_ServiceResponse`)을 "결과 0건"이 아니라 `KiprisAPIError`로 처리, 서버가 돌려준 오류 메시지에도 API 키 마스킹 적용
    - 출원번호 검증에서 전각 등 ASCII가 아닌 숫자 거부
    - 모든 도구 스키마에서 알 수 없는 필드를 오류로 알림 (`korean_patent_search`뿐 아니라 전체 도구), 필드 필터가 없는 도구 설명에서는 날짜/IPC/등록번호 안내를 제거
    - GitHub Actions 추가: CI(Python 3.10~3.13 매트릭스, ruff, mypy, 단위 테스트, extras 없는 핵심 검증, 빌드 산출물 검사)와 `v*.*.*` 태그 기반 릴리스 자동화

- 2026-11-29 (v0.1.0)
    - **호환성이 깨지는 변경**: 도구 반환 형식(DataFrame -> JSON 문자열 + artifact), 도구 이름(`patent_applicant_search` -> `korean_patent_applicant_search`), `desc_sort` API 기본값(False -> True), 입력 검증 추가, 고급검색 파라미터 이름, Python 3.10 이상 필요
    - 버그 수정: 키 없이 import 가능, 키워드 검색 KeyError, API 키 로그 노출, URL 인코딩 일원화 등
    - 구조 변경: 최상위 `langgraph/` 패키지를 `langchain_kipris_tools/langgraph_ext/`로 이동
        - `NodeTemplate` -> `langchain_kipris_tools.langgraph_ext.node`
        - `RedisSaver`, `AsyncRedisSaver` -> `langchain_kipris_tools.langgraph_ext.redis_checkpoint`
    - `langgraph`, `redis`는 선택 의존성으로 분리: `pip install langchain-kipris-tools[langgraph]`
    - 라이선스 표기를 Apache-2.0으로 통일
    - 패키지 관리를 poetry에서 uv로 변경 (PEP 621 `pyproject.toml`, `uv.lock`), `setup.py` 제거, Python 3.10 이상 필요
    - 리뷰 반영 (주의: 도구 반환 형식 변경)
        - 도구가 DataFrame 대신 JSON 문자열(content)을 반환하고, 원본 DataFrame/dict는 `ToolMessage.artifact`로 제공 (`tool.invoke(tool_call).artifact`)
        - 예외 로그에도 API 키가 남지 않도록 마스킹
        - Redis checkpoint 키의 구성 요소를 퍼센트 인코딩 (thread_id의 `$ * ? [` 등으로 인한 키 충돌/유출 방지)
        - Optional 인자가 `None`일 때 `"None"`이 전송되던 문제와 `_run` 기본값 불일치 수정
        - API 오류를 `KiprisAPIError`(ToolException)로 전파하고 도구는 오류 메시지를 LLM에 전달 (빈 결과와 구분). 서비스가 `successYN=N`을 돌려줄 때도 오류로 처리
        - 실서버 확인 반영: 서비스 오류 판정을 `header.resultCode`(정상 `00`, 키 오류 `30`, 파라미터 오류 `10`/`11`) 기준으로 변경 (기존에는 잘못된 키나 파라미터가 빈 결과로 묻혔음)
        - 고급검색(`korean_patent_search`) 파라미터 이름을 서버 기준으로 수정: `abst_cont`->`astrt_cont`, `inventor`->`inventors`, `right_holder`->`right_holer`, `international_open_number`->`internation_open_number`, `international_open_date`->`internation_open_date` (기존 이름은 API에서 별칭으로 계속 허용)
        - urllib3 DEBUG 로그에 API 키가 남지 않도록 마스킹
        - 자유검색 점검(실서버 확인): 고급검색과 같은 21개 검색 필드를 인식하며, 알 수 없는 필드는 서버가 오류 없이 무시하므로 `ValueError`로 미리 알림. 이전 이름(`abst_cont` 등)은 자동 변환
        - 입력 형식 정규화: 날짜는 `YYYYMMDD` 또는 `YYYYMMDD~YYYYMMDD` (`2025-01-23`, `2025.01.23`은 자동 변환), 문자열 앞뒤 공백 제거
        - 건수 상한 정정: `docs_count`/`num_of_rows`는 한 번에 최대 500건 (기존 설명의 "1-30"은 틀렸음)
        - 도구 설명에 입력 형식 안내와 "초당 100회 호출 제한" 추가 (호출 제한은 안내만 하며 클라이언트에서 강제하지는 않음)
        - 재리뷰 반영 1: `ToolMessage.artifact`를 `DataFrame`에서 JSON 값으로 변경 (checkpointer와 함께 쓰면 `Type is not msgpack serializable: ToolMessage`로 그래프가 중단되던 문제). 입력 오류(`KiprisInputError`)와 스키마 검증 오류를 메시지로 전달, 고급검색 도구의 알 수 없는 필드 거부와 예전 이름 변환, 출원번호 하이픈/공백 정규화
        - 재리뷰 반영 2: Redis saver(`thread_id`가 int여도 동작, `checkpoint_ns`가 없는 config는 모든 ns 조회, `before`에 `checkpoint_id`가 없으면 무시, TTL로 만료된 id를 읽을 때 인덱스에서 정리, `delete_thread`는 읽은 멤버만 제거해 동시 put이 고아 키가 되지 않음), `response.header` 없는 게이트웨이 오류 응답(`OpenAPI_ServiceResponse`)을 오류로 처리, 예외 `__context__`에 원본 요청 예외(API 키가 든 URL)가 남지 않도록 변경, 해외 도구에 `current_page >= 1`과 `sort_field`/`collection_values` 코드값 검증 추가
        - README에 사용 안내 섹션 추가(API 키, 도구 이름, 반환 형식, 오류 처리, 입력 형식, 검색 필터 필드, 테스트)하고, 한국 예제의 도구 이름 매핑 오류(`KeyError`) 수정
        - 실서버 테스트 추가: `.env`에 `KIPRIS_API_KEY`를 넣고 `uv run pytest -m live` (기본 실행에서는 제외)
        - Redis saver: `KEYS` 대신 (thread, ns)별 sorted set 인덱스 사용, `delete_thread`/`adelete_thread`, `ttl` 옵션, `limit=0`/`checkpoint_id` 처리, `decode_responses=True` 거부
        - 입력 검증 추가(`docs_start>=1`, `docs_count` 1~30, `sort_spec`/`lastvalue` 코드값), API 키 URL 인코딩, 타임아웃 기본 30초
        - `desc_sort` API 기본값을 도구와 같은 True(최신순)로 통일, 도구 이름 `patent_applicant_search` -> `korean_patent_applicant_search` (주의: 이름 변경)
        - `stringcase` 의존성 제거, 버전은 패키지 메타데이터에서 읽음, `load_dotenv()`는 import 시점이 아니라 API 객체 생성 시점에 실행

- 2024-12-28 
    - 해외 특허 검색 추가 
        - api/tool 추가 
            - 해외 특허 자유 검색
            - 해외 특허 출원인 검색
            - 해외 특허 출원 번호 검색
            - 해외 특허 국제 출원 번호 검색
            - 해외 특허 국제 공개 번호 검색
    - 해외 특허 검색 예제 코드 추가 
    - package/class 명칭 변경 
        - 한국 특허 : PatentKorean prefix 추가 
        - 해외 특허 : PatentForeign prefix 추가 
    - 한국 특허 출원 번호 검색 버그 수정


- 2024-12-25 
    - 패키지 의존성 변경
        - Langgraph 의존성 추가
        - Redis 의존성 추가
    - Langgraph의 graph에서 사용할 Node Template 추가
    - Langgraph의 checkpoint 추가
        - Redis 사용
        - 원본 : [link](https://github.com/langchain-ai/langgraph/blob/main/docs/docs/how-tos/persistence_redis.ipynb)
    - Kipris tool 패키지 구조 변경 내역 코드 반영.
        - LangchainKiprisKoreanTools 명칭 변경
        - LangchainKiprisTools -> LangchainKiprisKoreanTools 명칭 변경
    - 예제 코드 수정 
        패키지/클래스 변경에 따른 변경. 


- 2024-11-23
    - 한국 및 해외 검색 도구 추가를 위한 구조 변경
    - 특허 검색 API 추가
        - 권리자 검색
        - 출원번호 검색

- 2024-11-11
    - 테스트 코드 추가 
    - 예제 코드 추가 
    - 아규먼트 처리 로직 수정


- 2024-11-10
    - 최초 작성

## CI / 릴리스 자동화 (GitHub Actions)

- **CI (`.github/workflows/ci.yml`)**: `main`으로 push, PR 시 실행됩니다.
  - `unit`: Python 3.10 / 3.11 / 3.12 / 3.13 매트릭스에서 `ruff`, `mypy`, 단위 테스트 (`uv sync --locked`로 `uv.lock` 불일치도 검출)
  - `core-only`: `langgraph`/`redis` extra 없이 설치했을 때 핵심 기능과 테스트 확인
  - `build`: sdist/wheel을 빌드해 비밀 파일 포함 여부를 검사하고, `pip`로 새 venv에 설치해 import 확인
- **실서버 테스트(`live`)**: 기본 CI에서는 실행되지 않습니다. 저장소 시크릿 `KIPRIS_API_KEY`를 등록한 뒤 Actions 탭에서 `CI`를 수동 실행(`Run workflow`, `live` 체크)하세요. 시크릿이 없으면 건너뜁니다.
- **릴리스 (`.github/workflows/release.yml`)**: `v*.*.*` 태그를 push하면 태그와 `pyproject.toml` 버전이 같은지 확인하고 CI를 통과한 뒤 GitHub 릴리스를 만들어 wheel/sdist를 첨부합니다. 이미 수동으로 만든 릴리스가 있으면 노트는 유지하고 파일만 갱신합니다. **PyPI에는 배포하지 않습니다.**

```bash
# 릴리스 순서: pyproject.toml 버전 변경 -> 커밋/push -> 태그
git tag -a v0.1.1 -m "0.1.1" && git push origin v0.1.1
```

## 개발 환경 (uv)

```bash
uv sync --extra langgraph          # 개발 의존성 + langgraph 선택 기능 설치
uv run pytest                      # 테스트 실행
uv sync --group examples           # example/ 실행용 의존성 추가
```

실제 KIPRIS 서버를 호출하는 테스트는 기본 실행에서 제외되어 있으며, 프로젝트 루트의 `.env`(또는 환경변수)에 `KIPRIS_API_KEY`가 있을 때만 `uv run pytest -m live`로 실행됩니다.
