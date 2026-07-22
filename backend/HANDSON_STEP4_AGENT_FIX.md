# Step 4 Agent Workflow Hands-on

이 문서는 선생님 원본 레포의 `step_4_agent_fix` 브랜치를 가져온 뒤, 로컬 PC에서 PostgreSQL 기반 agent workflow를 실행하고 검증하는 절차를 정리한 것입니다.

핵심 목표는 사용자가 `송혜교 쌍문초등학교 6학년 진도 알려주세요`처럼 질문했을 때 LLM이 직접 답을 지어내는 것이 아니라, LangChain agent가 PostgreSQL 조회 tool을 호출해서 실제 DB 값으로 답변하게 만드는 것입니다.

## 1. 브랜치 받기

```bash
cd /home/chopper/workspace/50_AgenticAI
git fetch origin
git switch step_4_agent_fix
```

브랜치 확인:

```bash
git branch --show-current
```

결과가 `step_4_agent_fix`이면 맞습니다.

## 2. Python 가상환경 준비

프로젝트 루트에서 가상환경을 만들고 활성화합니다.

```bash
cd /home/chopper/workspace/50_AgenticAI
python3 -m venv .venv
source .venv/bin/activate
```

백엔드 의존성을 설치합니다.

```bash
cd backend
pip install -r requirements.txt
```

`requirements.txt`가 UTF-16 계열 인코딩으로 깨져 보이거나 설치가 실패하면, 수업 환경에서 제공한 설치 명령을 우선 사용하세요. 최소 실행에 중요한 패키지는 `fastapi`, `uvicorn`, `python-dotenv`, `langchain`, `langchain-community`, `langchain-core`, `psycopg-binary`입니다.

## 3. Ollama 모델 준비

로컬 LLM 서버가 필요합니다.

```bash
ollama serve
```

이미 실행 중이면 `address already in use`가 나올 수 있습니다. 그 경우 새로 띄울 필요 없습니다.

설치된 모델 확인:

```bash
ollama list
```

수업 원본 코드가 `cogito:14b`처럼 내 PC에 없는 모델을 하드코딩하고 있으면 실행이 실패합니다. 현재 로컬에서는 `qwen3:8b`를 사용하도록 수정했습니다.

필요하면 모델을 받습니다.

```bash
ollama pull qwen3:8b
```

## 4. PostgreSQL 준비

이 브랜치는 ChromaDB RAG가 아니라 PostgreSQL tool 조회 방식입니다. 다음 테이블이 필요합니다.

- `public.wj_members`
- `public.wj_members_progress`

테이블과 데이터가 있는지 확인합니다.

```bash
psql "$POSTGRESQL_CONNECTION_STRING" -c "select * from public.wj_members;"
psql "$POSTGRESQL_CONNECTION_STRING" -c "select * from public.wj_members_progress;"
```

송혜교 테스트 데이터 기준으로는 다음 값이 있어야 합니다.

- 이름: `송혜교`
- 학교: `쌍문초등학교`
- 학년: `6`
- 수업: `AI수학 프로그램`, `창의STEAM 수업`, `슬기로운 생활`

진도 조회 SQL은 `db_sql.py`에서 확인합니다. 로컬 DB 스키마가 `graywhale`이 아니라 `public`이면 SQL도 `public.wj_members`, `public.wj_members_progress`를 봐야 합니다.

## 5. `.env` 작성

`backend/.env` 파일을 만듭니다. 이 파일은 비밀키와 로컬 설정이 들어가므로 Git에 올리면 안 됩니다.

```env
POSTGRESQL_CONNECTION_STRING=postgresql://사용자:비밀번호@localhost:5432/DB이름
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
OLLAMA_NUM_PREDICT=1536
USE_AGENT_WORKFLOW=true
TAVILY_API_KEY=여기에_본인_TAVILY_API_KEY
```

Tavily API key는 agent workflow 수업에서 검색 tool을 쓰는 경우 필요합니다. 현재 진도 조회 흐름 자체는 PostgreSQL tool이 핵심이지만, 수업 전체 agent 구성을 맞추려면 `.env`에 넣어 두는 것이 좋습니다.

## 6. 원본 코드에서 필요한 수정

### 6.1 LLM 모델을 환경변수로 읽기

원본 코드가 아래처럼 되어 있으면 로컬에 해당 모델이 없을 때 실패합니다.

```python
llm = ChatOllama(model="cogito:14b")
```

다음처럼 바꿉니다.

```python
import os

llm = ChatOllama(
    model=os.getenv("OLLAMA_MODEL", "qwen3:8b"),
    base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
)
```

이렇게 하면 `.env`에서 `qwen3:8b`, `gemma`, `mistral` 등 로컬 설치 모델로 바꿔 테스트할 수 있습니다.

### 6.2 진도 질문은 `CHECK_PROGRESS`로 보내기

LLM 의도 분류가 흔들리면 `진도 알려주세요`를 일반 문의로 분류해서 tool 호출까지 못 갈 수 있습니다. 수업 실습에서는 agent tool 호출 검증이 중요하므로, 명백한 진도 질문은 `CHECK_PROGRESS`로 보내는 보정이 필요합니다.

```python
if "진도" in query.question:
    intent = "CHECK_PROGRESS"
else:
    intent = chain_intent["INTENT"].invoke({"question": query.question}).strip()
```

이 수정 후에는 첫 질문에서 `get_user_class_info`, 두 번째 질문에서 `get_user_class_progress_info`가 호출됩니다.

### 6.3 대화 memory를 `conversation_id`별로 분리하기

원본 코드처럼 `ConversationBufferMemory`를 전역으로 하나만 만들면, 새 `conversation_id`로 테스트해도 이전 테스트 대화가 prompt에 섞일 수 있습니다. 그러면 첫 질문인데도 tool을 다시 호출하지 않고 이전 답변을 보고 바로 최종 답변을 만들어 버릴 수 있습니다.

현재 수정본은 전역 LangChain memory를 제거하고, 이미 관리 중인 `ConversationState.history`를 LangChain message로 변환해 agent에 전달합니다.

```python
from langchain_core.messages import HumanMessage, AIMessage

def build_chat_history(history: list):
    messages = []
    for item in history:
        question = item.get("question")
        answer = item.get("answer")
        if question:
            messages.append(HumanMessage(content=question))
        if answer:
            messages.append(AIMessage(content=answer))
    return messages
```

그리고 agent 호출 시 현재 conversation의 history만 넘깁니다.

```python
chat_history = build_chat_history(conv["history"])
```

## 7. 백엔드 실행

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
source ../.venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8000
```

`address already in use`가 나오면 이미 8000 포트를 쓰는 서버가 있다는 뜻입니다.

확인:

```bash
lsof -iTCP:8000 -sTCP:LISTEN
```

기존 서버를 종료하거나 다른 포트로 실행합니다.

```bash
uvicorn main:app --host 127.0.0.1 --port 8001
```

프론트가 8000을 바라보고 있으면 포트를 바꿨을 때 프론트 API 주소도 같이 바꿔야 합니다.

## 8. 프론트엔드 실행

```bash
cd /home/chopper/workspace/50_AgenticAI/frontend
npm install
npm start
```

브라우저에서 `http://localhost:3000`으로 접속합니다.

프론트가 `/chat`으로 요청하고 백엔드 라우터가 `/chat/`이면 `307 Temporary Redirect`가 로그에 찍힐 수 있습니다. 동작은 되지만, 프론트 요청 URL을 `/chat/`로 맞추면 로그가 깔끔합니다.

## 9. 정상 동작 테스트

첫 번째 질문:

```text
송혜교 쌍문초등학교 6학년 진도 알려주세요
```

기대 흐름:

- intent: `CHECK_PROGRESS`
- tool: `get_user_class_info`
- DB 조회 결과: 수업 목록 3개
- 챗봇 답변: 어느 수업 진도를 볼지 물어봄

두 번째 질문:

```text
1. AI수학 프로그램 수업 진도 체크하고 싶어요
```

기대 흐름:

- tool: `get_user_class_progress_info`
- DB 조회 결과: AI수학 프로그램 진도
- 챗봇 답변: 지난달/이번달 진도 안내

예상 답변 내용:

```text
지난달엔 나눗셈/원 단원을 마쳤고,
이번달엔 분수/들이와무게 에서 [H6] 4.분수(2) 단원을 진행하고 있습니다.
```

## 10. 서버 로그에서 tool 호출 확인

백엔드 터미널 로그에 다음처럼 찍히면 정상입니다.

```text
[tool/start] [chain:AgentExecutor > tool:get_user_class_info]
```

그리고 첫 번째 tool 입력이 다음처럼 들어가야 합니다.

```text
{'user_name': '송혜교', 'user_school': '쌍문초등학교', 'user_grade': 6}
```

두 번째 질문에서는 다음 로그가 보여야 합니다.

```text
[tool/start] [chain:AgentExecutor > tool:get_user_class_progress_info]
```

입력 예시는 다음과 같습니다.

```text
{'user_name': '송혜교', 'class_data': 'AI수학 프로그램', 'class_id': 'S0000059'}
```

이 로그가 없다면 LLM이 DB tool을 호출하지 않은 것입니다. 그 경우 의도 분류, prompt, conversation state, 모델 응답 형식을 확인해야 합니다.

## 11. 자주 나는 문제

### 11.1 `address already in use`

8000 포트에 이미 백엔드가 떠 있는 상태입니다.

```bash
lsof -iTCP:8000 -sTCP:LISTEN
```

사용 중인 프로세스를 확인한 뒤 종료하거나 다른 포트로 실행합니다.

### 11.2 `relation "graywhale.wj_members" does not exist`

SQL이 `graywhale` 스키마를 보고 있는데 로컬 DB 테이블은 `public`에 있는 상태입니다. `db_sql.py`를 `public.wj_members`, `public.wj_members_progress` 기준으로 수정해야 합니다.

### 11.3 챗봇이 영어로 헛소리함

대부분 tool 호출 전에 LLM이 일반 답변을 생성한 경우입니다. 서버 로그에서 `[tool/start]`가 찍혔는지 먼저 확인합니다.

`진도` 질문인데도 `get_user_class_info`가 호출되지 않으면 intent가 `CHECK_PROGRESS`로 들어가지 않은 것입니다.

### 11.4 DB 조회는 되는데 답변이 이전 대화와 섞임

원본 코드에서는 `ConversationBufferMemory`가 전역으로 선언되어 여러 테스트 대화가 같은 메모리를 공유할 수 있습니다. 이 경우 서버 로그의 `chat_history`에 다른 conversation의 질문/답변이 들어갑니다.

현재 수정본은 `conversation_id`별 `ConversationState.history`만 agent에 전달하도록 바꿨습니다. 서버 로그에서 새 대화의 첫 요청이 `chat_history: []`로 시작하면 정상입니다.

## 12. 중요 체크리스트

- `.env`는 절대 Git에 올리지 않습니다.
- Tavily API key 같은 비밀키는 문서나 커밋 메시지에 쓰지 않습니다.
- 이 브랜치는 ChromaDB가 아니라 PostgreSQL tool 조회 방식입니다.
- 질문 1차에서는 수업 목록 조회 tool이 호출되어야 합니다.
- 질문 2차에서는 수업 진도 조회 tool이 호출되어야 합니다.
- 최종 답변은 LLM 지식이 아니라 DB 조회 결과를 바탕으로 생성되어야 합니다.
