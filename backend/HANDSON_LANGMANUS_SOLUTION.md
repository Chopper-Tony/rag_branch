# LangManus Solution Hands-on

이 문서는 선생님 원본 레포에서 `langmanus_solution` 브랜치를 가져온 뒤, 로컬 PC에서 LangGraph/LangManus 방식의 agent workflow를 실행하고 검증하는 절차입니다.

핵심 목표는 `송혜교 쌍문초등학교 6학년 진도 알려주세요` 같은 질문을 받았을 때 단순 rulebase 답변으로 끝내지 않고, LangGraph workflow가 planner/supervisor/agent를 거쳐 PostgreSQL 조회 tool을 호출한 뒤 실제 DB 값으로 답변하게 만드는 것입니다.

## 1. 브랜치 이동

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
git fetch origin
git switch langmanus_solution
git status --short --branch
```

브랜치가 `langmanus_solution`이면 맞습니다.

## 2. 이 브랜치 구조 이해

이 브랜치는 `step_4_agent_fix`의 단일 `main.py` agent 구조와 다릅니다.

주요 파일:

- `main.py`: FastAPI 진입점, `/chat`와 `/chat/` 라우터 제공
- `src/graph/builder.py`: LangGraph workflow 구성
- `src/graph/nodes.py`: coordinator, planner, supervisor, agent node 구현
- `src/agents/agents.py`: `user_class`, `class_progress`, `link_provider` agent 생성
- `src/tools/user_class.py`: 학생 수업 목록 PostgreSQL 조회 tool
- `src/tools/class_progress.py`: 선택 수업 진도 PostgreSQL 조회 tool
- `src/tools/db.py`: `POSTGRESQL_CONNECTION_STRING`으로 DB 연결
- `src/tools/db_sql.py`: 실제 조회 SQL
- `src/agents/llm.py`: Ollama LLM 설정

workflow 흐름:

```text
coordinator -> planner -> supervisor -> user_class/class_progress/link_provider -> end
```

진도 조회 핵심 tool:

- 1차 질문: `user_class_tool`
- 2차 질문: `class_progress_tool`

## 3. 가상환경 준비

프로젝트 루트에 가상환경을 만듭니다.

```bash
cd /home/chopper/workspace/50_AgenticAI
python3 -m venv .venv
source .venv/bin/activate
```

백엔드로 이동합니다.

```bash
cd backend
```

LangManus 실행에 필요한 패키지는 `requirement_langmanus3.txt`를 기준으로 설치합니다.

```bash
pip install -r requirement_langmanus3.txt
```

`requirements.txt`는 인코딩이 깨져 보일 수 있으므로, 이 브랜치에서는 `requirement_langmanus3.txt`를 우선 사용합니다.

Tavily 검색 tool까지 쓰려면 추가로 필요할 수 있습니다.

```bash
pip install tavily-python
```

## 4. `.env` 작성

`backend/.env` 파일을 만듭니다. 이 파일은 Git에 올리면 안 됩니다.

```env
POSTGRESQL_CONNECTION_STRING=postgresql://사용자:비밀번호@localhost:5432/DB이름

USE_AGENT_WORKFLOW=true

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
OLLAMA_TEMPERATURE=0
OLLAMA_NUM_PREDICT=1536
OLLAMA_KEEP_ALIVE=10m

TAVILY_API_KEY=본인_TAVILY_API_KEY
```

중요한 값:

- `USE_AGENT_WORKFLOW=true`: 이 값이 있어야 LangGraph agent workflow가 켜집니다.
- `OLLAMA_MODEL`: 내 PC에 설치된 Ollama 모델명이어야 합니다.
- `POSTGRESQL_CONNECTION_STRING`: `src/tools/db.py`에서 필수로 읽습니다.
- `TAVILY_API_KEY`: `search_before_planning=true` 또는 Tavily search tool을 쓰는 흐름에서 필요합니다.

`USE_AGENT_WORKFLOW`가 없거나 `false`이면 `main.py`가 기본 안내 답변만 반환합니다. 수업 의도대로 agent workflow를 보려면 반드시 `true`로 둡니다.

## 5. Ollama 준비

Ollama 서버를 실행합니다.

```bash
ollama serve
```

이미 실행 중이면 새로 띄우지 않아도 됩니다.

설치 모델 확인:

```bash
ollama list
```

`OLLAMA_MODEL=qwen3:8b`로 쓸 경우 모델이 없으면 받습니다.

```bash
ollama pull qwen3:8b
```

모델 단독 응답 확인:

```bash
curl --max-time 90 -s http://127.0.0.1:11434/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen3:8b","prompt":"안녕. 한 문장으로 답해줘.","stream":false,"options":{"num_predict":32}}'
```

여기서도 응답이 늦으면 백엔드 문제가 아니라 Ollama 모델 실행이 느린 상태입니다.

## 6. PostgreSQL 준비

이 브랜치의 진도 조회는 ChromaDB가 아니라 PostgreSQL tool 조회입니다.

필요 테이블:

- `wj_members`
- `wj_members_progress`

현재 `src/tools/db_sql.py`는 스키마명을 붙이지 않고 아래처럼 조회합니다.

```sql
SELECT * FROM wj_members
SELECT * FROM wj_members_progress
```

따라서 DB의 `search_path`가 해당 테이블을 찾을 수 있어야 합니다. 로컬 테이블이 `public` 스키마에 있으면 보통 그대로 동작합니다.

DB 확인:

```bash
psql "$POSTGRESQL_CONNECTION_STRING" -c "select * from wj_members;"
psql "$POSTGRESQL_CONNECTION_STRING" -c "select * from wj_members_progress;"
```

송혜교 테스트 기준 데이터:

- `wj_members`
  - `user_name`: `송혜교`
  - `user_school`: `쌍문초등학교`
  - `user_grade`: `6`
- `wj_members_progress`
  - `AI수학 프로그램`
  - `창의STEAM 수업`
  - `슬기로운 생활`

## 7. 백엔드 실행

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
source ../.venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8000
```

정상 실행 주소:

```text
http://127.0.0.1:8000
```

`address already in use`가 나오면 이미 8000 포트를 쓰는 프로세스가 있습니다.

```bash
lsof -iTCP:8000 -sTCP:LISTEN
```

기존 서버를 종료하거나 다른 포트로 실행합니다.

```bash
uvicorn main:app --host 127.0.0.1 --port 8010
```

프론트가 `localhost:8000`을 바라보고 있으면 백엔드는 8000번으로 실행하는 편이 가장 단순합니다.

## 8. 프론트엔드 실행

프론트 폴더에서 실행합니다.

```bash
cd /home/chopper/workspace/50_AgenticAI/frontend
npm install
npm start
```

브라우저:

```text
http://localhost:3000
```

프론트가 `/chat`으로 요청해도 이 브랜치의 `main.py`는 `/chat`와 `/chat/`를 둘 다 받습니다.

## 9. API 직접 테스트

### 9.1 Agent workflow가 꺼진 상태 확인

`.env`에 `USE_AGENT_WORKFLOW=true`가 없으면 기본 안내 답변만 나옵니다.

```bash
curl -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"송혜교 쌍문초등학교 6학년 진도 알려주세요","conversation_id":"lm-off-test"}'
```

이 경우 tool 호출이 아니라 `default_answer()` 흐름입니다. 수업용 agent workflow 검증에는 충분하지 않습니다.

### 9.2 Agent workflow 1차 질문

`.env`에 `USE_AGENT_WORKFLOW=true`를 넣고 백엔드를 재시작한 뒤 테스트합니다.

```bash
curl --max-time 300 -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"송혜교 쌍문초등학교 6학년 진도 알려주세요"}],"conversation_id":"lm-flow-1","debug":false,"deep_thinking_mode":false,"search_before_planning":false}'
```

기대 흐름:

- coordinator가 planner로 넘김
- planner가 `user_class` 계획 생성
- supervisor가 `user_class` 선택
- `user_class_tool`이 PostgreSQL에서 수업 목록 조회

서버 로그에서 확인할 문자열:

```text
user_class_tool_start_user_name: 송혜교, user_school: 쌍문초등학교, user_grade: 6
```

### 9.3 Agent workflow 2차 질문

이 브랜치의 `main.py`는 서버 내부에서 `conversation_id`별 history를 직접 저장하지 않습니다. 프론트처럼 `messages` 배열에 이전 대화를 같이 보내야 2차 질문 맥락이 유지됩니다.

```bash
curl --max-time 300 -s -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "messages": [
      {"role":"user","content":"송혜교 쌍문초등학교 6학년 진도 알려주세요"},
      {"role":"assistant","content":"네. 고객님 자녀분 쌍문초등학교 6학년 송혜교님은 1. AI수학 프로그램 2. 창의STEAM 수업 3. 슬기로운 생활 수업을 듣고 있네요. 3개의 수업 중 어느 수업 진도를 체크하고 싶으신가요?"},
      {"role":"user","content":"1. AI수학 프로그램 수업 진도 체크하고 싶어요"}
    ],
    "conversation_id":"lm-flow-1",
    "debug":false,
    "deep_thinking_mode":false,
    "search_before_planning":false
  }'
```

기대 흐름:

- planner가 `class_progress` 계획 생성
- supervisor가 `class_progress` 선택
- `class_progress_tool`이 PostgreSQL에서 AI수학 프로그램 진도 조회

서버 로그에서 확인할 문자열:

```text
class_progress_tool_start_user_name: 송혜교, class_data: AI수학 프로그램
```

예상 답변 내용:

```text
지난달엔 나눗셈/원 단원을 마쳤고,
이번달엔 분수/들이와무게 에서 [H6] 4.분수(2) 단원을 진행하고 있습니다.
```

## 10. 서버 로그로 정상 여부 판단

정상적인 agent workflow라면 로그에 아래 단계들이 보입니다.

```text
Starting workflow with user input
Coordinator talking
Planner_generating_full_plan
Supervisor_evaluating_next_action
Supervisor delegating to: user_class
user_class_tool_start_user_name
```

2차 질문에서는 다음이 보여야 합니다.

```text
Supervisor delegating to: class_progress
class_progress_tool_start_user_name
```

이 로그 없이 답변만 나오면 rulebase fallback이거나 LLM이 tool 없이 답을 만든 것입니다.

## 11. 자주 나는 문제

### 11.1 `USE_AGENT_WORKFLOW=true`를 안 넣음

증상:

- 답변은 빠르게 오지만 tool 호출 로그가 없음
- `user_class_tool_start_user_name` 로그가 없음

해결:

```env
USE_AGENT_WORKFLOW=true
```

저장 후 백엔드를 재시작합니다.

### 11.2 Tavily API key 없음

증상:

- search tool 초기화 또는 검색 단계에서 오류 가능

해결:

```env
TAVILY_API_KEY=본인_Tavily_API_키
```

진도 조회 자체는 PostgreSQL tool이 핵심이지만, LangManus 수업 구조를 그대로 쓰려면 Tavily key도 넣어 두는 것이 좋습니다.

### 11.3 LLM 응답이 너무 느림

로컬 Ollama는 모델에 따라 1분 이상 걸릴 수 있습니다. `curl --max-time 300`처럼 5분 정도는 기다릴 수 있게 테스트합니다.

빠른 모델 우선순위는 보통 다음 순서로 봅니다.

```text
mistral:latest -> qwen3:8b -> gemma 계열 큰 모델
```

정확도와 한국어 tool 호출 안정성은 모델마다 다르므로, 빠른 확인은 `mistral`, 수업 시연 안정성은 `qwen3:8b`를 먼저 권장합니다.

### 11.4 DB relation 오류

증상:

```text
relation "wj_members" does not exist
```

해결:

- 테이블이 실제로 있는지 확인
- `POSTGRESQL_CONNECTION_STRING`이 올바른 DB를 보는지 확인
- 테이블이 `public` 외 스키마에 있으면 `src/tools/db_sql.py`에 스키마명을 붙이거나 DB `search_path`를 조정

### 11.5 2차 질문에서 진도 tool을 안 탐

이 브랜치는 백엔드가 `conversation_id`만으로 이전 대화를 자동 복원하지 않습니다. 프론트처럼 `messages` 배열에 이전 대화까지 포함해야 합니다.

`question` 하나만 보내는 curl로 2차 질문을 하면 planner가 이름/학교/학년/수업목록 맥락을 모를 수 있습니다.

## 12. 중요 체크리스트

- `.env`는 Git에 올리지 않습니다.
- Tavily API key는 문서, 커밋 메시지, GitHub에 남기지 않습니다.
- 수업 의도대로 보려면 `USE_AGENT_WORKFLOW=true`가 필수입니다.
- 이 브랜치의 진도 조회는 PostgreSQL tool 기반입니다.
- 1차 질문은 `user_class_tool` 호출을 확인합니다.
- 2차 질문은 `class_progress_tool` 호출을 확인합니다.
- 프론트 테스트에서는 `messages` 배열이 대화 히스토리를 들고 가는지 확인합니다.
