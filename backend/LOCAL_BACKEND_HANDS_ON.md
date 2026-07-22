# 로컬 백엔드 실행 핸즈온

## 1. 브랜치 확인

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
git checkout step_4_agent_fix
git status --short --branch
```

이번 해결 브랜치는 `langmanus`에서 작업한 뒤 `langmanus_solution`으로 올립니다.

## 2. 환경변수 확인

`backend/.env`에 아래 값이 있어야 합니다.

```env
POSTGRESQL_CONNECTION_STRING="postgresql://chatbot01:chatbot01@localhost:5432/chatbot"
OLLAMA_BASE_URL=http://localhost:11434
```

PostgreSQL은 로컬 `localhost:5432`에서 접근 가능해야 하고, DB/계정 정보는 아래와 같아야 합니다.

```text
database: chatbot
user: chatbot01
password: chatbot01
host: localhost
port: 5432
```

## 3. 의존성 설치

이미 가상환경이 있으면 활성화만 합니다.

```bash
cd /home/chopper/workspace/50_AgenticAI
source .venv/bin/activate
cd backend
```

의존성이 없거나 새 환경이면 설치합니다.

```bash
pip install -r requirements.txt
```

## 4. 로컬 의존 서비스 확인

PostgreSQL 연결 확인:

```bash
python -c 'from dotenv import load_dotenv; load_dotenv(); from db import PostgreSqlDB; db = PostgreSqlDB(); print(db.fetch_one("select 1 as ok"))'
```

Ollama 연결 확인:

```bash
curl http://localhost:11434/api/tags
```

현재 `main.py`는 `gemma4:12b-it-q4_K_M` 모델을 사용합니다. 로컬 Ollama에 모델이 없으면 먼저 받아야 합니다.

```bash
ollama pull gemma4:12b-it-q4_K_M
```

## 5. 백엔드 실행

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
source ../.venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8000
```

정상 실행 후 API 주소:

```text
http://127.0.0.1:8000
```

만약 8000 포트가 이미 사용 중이면 포트만 바꿔 실행합니다.

```bash
uvicorn main:app --host 127.0.0.1 --port 8010
```

## 6. 간단 테스트

다른 터미널에서 실행합니다.

```bash
curl -X POST http://127.0.0.1:8000/chat/ \
  -H "Content-Type: application/json" \
  -d '{"question":"초등학교 딸 수업진도를 체크할 수 있나요?","conversation_id":"local-test-1"}'
```

응답 JSON에 `answer`, `intent`, `current_step` 등이 반환되면 백엔드 호출은 성공입니다.

## 이번 실행 기록

- 기준 브랜치: `langmanus`
- 업로드 브랜치: `langmanus_solution`
- 수정 파일: `backend/main.py`, `backend/LOCAL_BACKEND_HANDS_ON.md`
- DB 연결 문자열: `postgresql://chatbot01:chatbot01@localhost:5432/chatbot`
- `docker-compose-dev.yml`의 `REACT_APP_URL`, `REACT_APP_API_URL`을 localhost 주소로 변경
- 로컬 Python이 3.12라서 `psycopg-binary`를 `3.3.4`로 조정
- `uvicorn main:app --host 127.0.0.1 --port 8010` 실행 성공
- `GET http://127.0.0.1:8010/docs` 응답: `200`
- 이후 모델을 `gemma4:12b-it-q4_K_M`로 변경
- `POST /chat/` 호출은 5분 타임아웃 기준으로도 첫 LLM 의도분류 호출에서 응답 없음

## 응답 지연 수정 기록

### 원인

- `/chat/` 요청이 첫 의도분류 LLM 호출에서 오래 멈추면 프론트에 답변이 내려오지 않았습니다.
- 일부 intent 분기에서는 `answer` 값이 설정되지 않은 상태로 `answer.strip()`까지 내려가서 에러 JSON만 반환될 수 있었습니다.
- `conversation_id`가 비어 있으면 대화 상태 키가 `None`으로 저장될 수 있었습니다.

### 수정 내용

- `main.py`에 키워드 기반 intent 분류를 추가했습니다.
- 기본 실행에서는 LLM 의도분류와 LLM 답변 생성을 끄고, 즉시 반환 가능한 안내 답변을 사용합니다.
- 모든 `/chat/` 응답에 `answer`, `conversation_id`, `intent`, `current_step`, `is_reset`, `context`가 포함되도록 했습니다.
- 프론트가 보내는 `{ "messages": [...] }` 요청과 직접 테스트용 `{ "question": "..." }` 요청을 둘 다 받도록 했습니다.
- 프론트 기존 코드가 읽는 `response.data.response`와 백엔드 직접 테스트용 `answer`를 둘 다 반환하도록 했습니다.
- 수업진도 첫 질문은 LLM이나 DB 조회를 기다리지 않고 바로 자녀 정보 요청 답변을 반환합니다.
- LLM을 다시 사용하려면 `.env`에 아래 값을 명시적으로 추가합니다.

```env
USE_AGENT_WORKFLOW=true
```

LLM을 켜면 Ollama 모델 속도에 따라 다시 응답이 늦어질 수 있습니다. 로컬 데모와 프론트 연동 확인은 기본값, 즉 위 옵션을 비워둔 상태를 권장합니다.

### 수정 후 검증

백엔드 실행:

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
source ../.venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8010
```

API 직접 테스트:

```bash
curl -s -X POST http://127.0.0.1:8010/chat/ \
  -H "Content-Type: application/json" \
  -d '{"question":"초등학교 딸 수업진도를 체크할 수 있나요?","conversation_id":"local-test-progress"}'
```

정상 응답 예시:

```json
{
  "answer": "안녕하세요 학습지 챗봇입니다.\n자녀분 수업진도를 체크하려고 하시는군요? 우선 자녀분 아이디나 학교/학년/이름을 말씀해 주실 수 있나요?",
  "response": "안녕하세요 학습지 챗봇입니다.\n자녀분 수업진도를 체크하려고 하시는군요? 우선 자녀분 아이디나 학교/학년/이름을 말씀해 주실 수 있나요?",
  "conversation_id": "local-test-progress",
  "intent": "CLASS_PROGRESS",
  "current_step": null,
  "is_reset": false,
  "context": {}
}
```

추가 검증:

```bash
curl -s -X POST http://127.0.0.1:8010/chat/ \
  -H "Content-Type: application/json" \
  -d '{"question":"안녕하세요","conversation_id":"local-test-greeting"}'

curl -s -X POST http://127.0.0.1:8010/chat/ \
  -H "Content-Type: application/json" \
  -d '{"question":"로그인이 안돼요","conversation_id":"local-test-membership"}'
```

세 요청 모두 즉시 `answer`가 포함된 JSON을 반환하면 정상입니다.

프론트와 동일한 요청 형식도 확인합니다.

```bash
curl -s -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"초등학생 딸의 진도를 알려주세요"}],"debug":false,"deep_thinking_mode":false,"search_before_planning":false}'
```

응답에 `response` 문자열이 포함되면 프론트 화면에 `[object Object]`가 아니라 챗봇 답변이 표시됩니다.

## 프론트에서 테스트하는 방법

프론트엔드가 `localhost:3000`에서 실행 중이고 `REACT_APP_API_URL`이 `http://localhost:8000` 또는 실행 중인 백엔드 포트로 맞춰져 있어야 합니다.

백엔드를 8000번 포트로 실행했다면:

```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```

프론트에서 아래처럼 질문하면 됩니다.

```text
초등학교 딸 수업진도를 체크할 수 있나요?
```

예상 답변:

```text
안녕하세요 학습지 챗봇입니다.
자녀분 수업진도를 체크하려고 하시는군요? 우선 자녀분 아이디나 학교/학년/이름을 말씀해 주실 수 있나요?
```

백엔드를 8010번 포트로 실행했다면 프론트의 API 주소도 `http://localhost:8010`으로 맞춰야 합니다. `docker-compose-dev.yml`은 현재 `http://localhost:8000`을 바라보도록 되어 있으므로, 프론트에서 바로 테스트하려면 백엔드는 8000번으로 실행하는 편이 가장 단순합니다.

## Agent workflow 모드 실행

Agent workflow 수업용으로 실행할 때는 `backend/.env`에 아래 값을 로컬로 설정합니다. `.env`는 `.gitignore`에 포함되어 있으므로 Git에 올리지 않습니다.

```env
USE_AGENT_WORKFLOW=true
TAVILY_API_KEY=발급받은_Tavily_API_키
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=mistral:latest
OLLAMA_NUM_PREDICT=256
OLLAMA_KEEP_ALIVE=10m
```

필요 패키지:

```bash
source ../.venv/bin/activate
pip install langchain==0.3.26 langchain-community==0.3.27 langchain-core==0.3.68 langchain-ollama==0.3.3 langchain-openai==0.3.27 langchain-deepseek==0.1.3 langgraph==0.5.1 langgraph-checkpoint==2.1.0 langgraph-prebuilt==0.5.2 langgraph-sdk==0.1.72 langchain-experimental==0.3.4 tavily-python
```

Ollama가 모델 요청에서 오래 멈추면 백엔드 문제가 아니라 Ollama 런타임이 막힌 상태일 수 있습니다. 이때는 Ollama를 재시작하고 단독 호출부터 확인합니다.

```bash
pgrep -af ollama
kill <ollama serve PID> <llama-server PID>
ollama serve
```

다른 터미널에서 모델 단독 응답을 확인합니다.

```bash
curl --max-time 90 -s -w '\nTIME_TOTAL:%{time_total}\n' http://127.0.0.1:11434/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"model":"mistral:latest","prompt":"안녕. 한 문장으로 답해줘.","stream":false,"options":{"num_predict":32,"num_ctx":1024}}'
```

정상이라면 몇 초 안에 응답이 오고, 그 다음 백엔드를 실행합니다.

```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```

Agent workflow 모드 검증:

```bash
curl --max-time 300 -s -i -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"초등학생 딸의 진도를 알려주세요"}],"debug":false,"deep_thinking_mode":false,"search_before_planning":false}'
```

검증된 정상 응답 예:

```json
{
  "answer": "안녕하세요 학습지 챗봇입니다.\n자녀분 수업진도를 확인하려면 자녀의 이름, 학교, 학년을 알려주세요.",
  "response": "안녕하세요 학습지 챗봇입니다.\n자녀분 수업진도를 확인하려면 자녀의 이름, 학교, 학년을 알려주세요.",
  "intent": "CLASS_PROGRESS",
  "context": {}
}
```
