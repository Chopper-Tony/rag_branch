# step3_postgre 핸즈온: PostgreSQL pgvector RAG 실행

작성일: 2026-07-22
대상 브랜치: `step3_postgre`

이 문서는 학생들이 로컬 PC에서 `step3_postgre` 브랜치의 PostgreSQL pgvector 기반 RAG 챗봇을 실행하기 위한 절차다.

## 1. 목표

이번 step3의 목표는 xlsx 데이터를 읽어서 PostgreSQL pgvector 테이블에 임베딩으로 적재하고, FastAPI 백엔드와 React 프론트엔드로 질의응답을 실행하는 것이다.

최종 실행 구조:

```text
React frontend
  -> http://localhost:8002/chat/
FastAPI backend
  -> LlamaIndex QueryEngine
  -> PostgreSQL pgvector table public.data_tmp_chatbot_00
  -> Ollama or OpenRouter LLM
```

## 2. 사전 준비

필요한 것:

- Ubuntu 계열 Linux 환경
- Python virtualenv 또는 `.venv`
- PostgreSQL 16
- PostgreSQL 접속 정보
- Ollama와 로컬 모델 또는 OpenRouter API key
- Node.js/npm

이 실습 기준 PostgreSQL 정보:

```text
Host: localhost
Port: 5432
Database: chatbot
Username: chatbot01
Password: chatbot01
```

## 3. 브랜치 확인

새 브랜치를 만들지 않는다. 기존 브랜치 `step3_postgre`를 사용한다.

```bash
cd /home/chopper/workspace/50_AgenticAI
git checkout step3_postgre
git status --short --branch
```

정상 예:

```text
## step3_postgre...origin/step3_postgre
```

## 4. PostgreSQL 상태 확인

PostgreSQL이 떠 있는지 확인한다.

```bash
PGPASSWORD=chatbot01 pg_isready -h localhost -p 5432 -U chatbot01 -d chatbot
```

정상 예:

```text
localhost:5432 - accepting connections
```

접속 계정과 DB를 확인한다.

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "select current_database(), current_user;"
```

정상 예:

```text
 current_database | current_user
------------------+--------------
 chatbot          | chatbot01
```

## 5. DB와 계정이 없을 때만 생성

이미 `chatbot` DB와 `chatbot01` 계정이 있으면 이 단계는 건너뛴다.

```bash
sudo -u postgres psql
```

psql 안에서 실행:

```sql
CREATE USER chatbot01 WITH PASSWORD 'chatbot01';
CREATE DATABASE chatbot OWNER chatbot01;
\q
```

다시 접속 확인:

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "select current_database(), current_user;"
```

## 6. pgvector 설치

PostgreSQL 서버에 pgvector OS 패키지를 설치한다.

```bash
sudo apt-get update
sudo apt-get install -y postgresql-16-pgvector
```

`chatbot` DB에 vector extension을 활성화한다.

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

확인:

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "select extname, extversion from pg_extension where extname='vector';"
```

정상 예:

```text
 extname | extversion
---------+------------
 vector  | 0.6.0
```

## 7. backend/.env 작성

`backend/.env`를 만든다. 이미 있으면 아래 값 기준으로 맞춘다.

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
```

파일 내용:

```env
POSTGRES_DB=chatbot
POSTGRES_HOST=localhost
POSTGRES_USER=chatbot01
POSTGRES_PASSWORD=chatbot01
DB_PORT=5432

# OpenRouter를 쓰려면 여기에 key를 넣는다.
# 비워두면 로컬 Ollama를 사용한다.
OPENROUTER_API_KEY=
OPENROUTER_MODEL=openai/gpt-oss-120b:free

# OPENROUTER_API_KEY가 비어 있을 때 사용한다.
OLLAMA_MODEL=mistral:latest
OLLAMA_BASE_URL=http://localhost:11434
```

## 8. Python 의존성 설치

프로젝트 루트에서 실행한다.

```bash
cd /home/chopper/workspace/50_AgenticAI
.venv/bin/python -m pip install -r backend/requirements.txt
```

import 확인:

```bash
.venv/bin/python - <<'PY'
mods = [
    'fastapi',
    'uvicorn',
    'dotenv',
    'llama_index.core',
    'llama_index.vector_stores.postgres',
    'llama_index.llms.openrouter',
    'llama_index.llms.ollama',
    'llama_index.embeddings.huggingface',
    'pandas',
    'psycopg2',
    'openpyxl',
]

for mod in mods:
    __import__(mod)
    print(f'OK {mod}')
PY
```

모두 `OK`가 나오면 Python 의존성은 준비됐다.

## 9. Ollama 준비

OpenRouter API key를 쓰지 않는 경우 로컬 Ollama가 필요하다.

Ollama 상태 확인:

```bash
ollama list
```

`mistral:latest`가 없으면 받는다.

```bash
ollama pull mistral:latest
```

Ollama API 확인:

```bash
curl -sS http://localhost:11434/api/tags
```

응답 JSON에 모델 목록이 보이면 정상이다.

## 10. 데이터 파일 확인

이번 실습은 xlsx 데이터를 사용한다.

```bash
ls -la /home/chopper/workspace/50_AgenticAI/backend/data
```

필요 파일:

```text
D12-C1-2-소장.xlsx
```

주의:

`wj_members`, `wj_members_progress` 같은 일반 SQL 테이블은 이번 RAG가 직접 조회하는 테이블이 아니다. `step3_postgre`는 임베딩 스크립트가 생성하는 pgvector 테이블 `public.data_tmp_chatbot_00`을 사용한다.

## 11. xlsx 로딩 확인

DB 적재 전에 xlsx가 정상적으로 읽히는지 확인한다.

```bash
cd /home/chopper/workspace/50_AgenticAI/backend/src
../../.venv/bin/python - <<'PY'
from pathlib import Path
from embedding_postgre import load_files, split

docs = load_files(Path('../data').resolve())
nodes = split(docs)
print(f'docs={len(docs)}')
print(f'nodes={len(nodes)}')
PY
```

정상 예:

```text
Found files: ['D12-C1-2-소장.xlsx']
docs=61
nodes=61
```

## 12. PostgreSQL에 임베딩 적재

```bash
cd /home/chopper/workspace/50_AgenticAI/backend/src
../../.venv/bin/python embedding_postgre.py
```

정상 예:

```text
Found files: ['D12-C1-2-소장.xlsx']
-----> nodes = split(docs) OK
Generating embeddings: 100%
Embedding Postgre Success
```

생성된 RAG 테이블을 확인한다.

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "select to_regclass('public.data_tmp_chatbot_00') as rag_table;"
```

정상 예:

```text
      rag_table
---------------------
 data_tmp_chatbot_00
```

row 수 확인:

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "select count(*) as rag_rows from public.data_tmp_chatbot_00;"
```

정상 예:

```text
 rag_rows
----------
       61
```

## 13. 백엔드 실행

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
../.venv/bin/python main.py
```

정상 예:

```text
Uvicorn running on http://0.0.0.0:8002
```

백엔드는 계속 켜둔다.

## 14. 백엔드 API 테스트

새 터미널에서 실행한다.

```bash
curl -sS -X POST http://localhost:8002/chat/ \
  -H 'Content-Type: application/json' \
  -d '{"query":"원고는 누구인가요?"}'
```

정상 예:

```json
{"answer":"..."}
```

HTTP 200이면 백엔드와 RAG 연결이 동작한다.

## 15. 프론트엔드 실행

새 터미널에서 실행한다.

```bash
cd /home/chopper/workspace/50_AgenticAI/frontend
npm install
npm start
```

브라우저:

```text
http://localhost:3000
```

프론트엔드는 `frontend/src/components/Chat.js`에서 백엔드로 아래 주소를 호출한다.

```text
http://localhost:8002/chat
```

## 16. 자주 나는 오류

### extension "vector" is not available

원인:

PostgreSQL 서버에 pgvector OS 패키지가 설치되지 않았다.

해결:

```bash
sudo apt-get install -y postgresql-16-pgvector
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

### relation "public.data_tmp_chatbot_00" does not exist

원인:

임베딩 적재를 아직 하지 않았거나 실패했다.

해결:

```bash
cd /home/chopper/workspace/50_AgenticAI/backend/src
../../.venv/bin/python embedding_postgre.py
```

### Ollama connection refused

원인:

OpenRouter key가 비어 있는데 Ollama 서버가 실행 중이 아니다.

해결:

```bash
ollama list
ollama pull mistral:latest
```

필요하면 Ollama 서비스를 시작한다.

### wj_members 테이블에는 데이터가 있는데 RAG가 안 됨

원인:

`wj_members`, `wj_members_progress`는 일반 SQL 실습 테이블이다. 현재 `step3_postgre` RAG 코드는 이 테이블을 직접 조회하지 않는다.

해결:

`embedding_postgre.py`를 실행해서 `public.data_tmp_chatbot_00`을 생성해야 한다.

## 17. 최종 체크리스트

아래가 모두 맞으면 실습 성공이다.

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "select extname from pg_extension where extname='vector';"
```

```text
vector
```

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot \
  -c "select count(*) from public.data_tmp_chatbot_00;"
```

```text
61
```

```bash
curl -sS -X POST http://localhost:8002/chat/ \
  -H 'Content-Type: application/json' \
  -d '{"query":"원고는 누구인가요?"}'
```

```text
HTTP 200 응답과 answer JSON
```

## 18. 종료

백엔드 종료:

```text
Ctrl+C
```

프론트엔드 종료:

```text
Ctrl+C
```
