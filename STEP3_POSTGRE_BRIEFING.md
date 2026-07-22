# step3_postgre 실행 브리핑

작성일: 2026-07-22
브랜치: step3_postgre

## 목표

`step3_postgre` 브랜치를 로컬 직접 실행 기준으로 정리하고, PostgreSQL pgvector 기반 RAG 실행까지 검증한다.

## 확인한 로컬 PostgreSQL 정보

`/home/chopper/Pictures/Screenshots/postgre정보.png` 기준:

- Host: localhost
- Port: 5432
- Database: chatbot
- Username: chatbot01
- Password: chatbot01

샌드박스 밖에서 접속 확인:

```bash
PGPASSWORD=chatbot01 pg_isready -h localhost -p 5432 -U chatbot01 -d chatbot
```

결과:

```text
localhost:5432 - accepting connections
```

## 수정 사항

### backend/.env

이전:

- 오래된 `OPENAI_API_KEY`가 남아 있었다.
- 오래된 원격 PostgreSQL 연결 문자열 `POSTGRESQL_CONNECTION_STRING`만 있었다.
- 현재 코드가 읽는 `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DB_PORT`가 없었다.

이후:

- 로컬 PostgreSQL 기준으로 수정했다.
- `POSTGRES_DB=chatbot`
- `POSTGRES_HOST=localhost`
- `POSTGRES_USER=chatbot01`
- `POSTGRES_PASSWORD=chatbot01`
- `DB_PORT=5432`
- `OPENROUTER_API_KEY`가 비어 있으면 로컬 Ollama를 사용하도록 설정했다.

### backend/main.py

이전:

- `OpenRouter`를 top-level import해서 패키지가 없으면 서버 시작 전 import 단계에서 실패했다.
- `.env`에 `OPENROUTER_API_KEY`가 없으면 OpenRouter 설정이 비어 있는 상태로 실행될 수 있었다.
- PostgreSQL 기본 DB가 `hycu_dropout`이었다.
- pgvector가 설치되어 있지 않아도 늦게 실패했다.

이후:

- `OPENROUTER_API_KEY`가 있을 때만 `OpenRouter`를 lazy import하도록 수정했다.
- `OPENROUTER_API_KEY`가 없으면 `OLLAMA_MODEL`, `OLLAMA_BASE_URL` 기반 로컬 Ollama로 fallback하도록 수정했다.
- PostgreSQL 기본 DB를 `chatbot`으로 수정했다.
- 서버 시작 시 `pgvector` 설치 여부를 먼저 확인하고, 없으면 명확한 RuntimeError를 내도록 수정했다.

### backend/src/embedding_postgre.py

이전:

- PostgreSQL 기본 DB가 `hycu_dropout`이었다.
- pgvector가 없어도 임베딩 61개를 먼저 생성한 뒤 DB insert 단계에서 실패했다.
- 실패해도 스크립트가 exit code 0으로 끝날 수 있었다.

이후:

- PostgreSQL 기본 DB를 `chatbot`으로 수정했다.
- 임베딩 생성 전에 PostgreSQL 서버에 `vector` extension이 설치 가능한지 사전 점검하도록 수정했다.
- 실패 시 예외를 다시 raise해서 exit code 1로 끝나도록 수정했다.

### backend/requirements.txt

이전:

- UTF-16 인코딩이라 pip가 환경에 따라 제대로 읽지 못할 수 있었다.
- 대부분 `>=` 버전 범위라 pip resolver가 오래 걸렸다.
- OpenRouter, pgvector, pandas, psycopg2 실행 의존성이 현재 `.venv`에 빠져 있었다.

이후:

- UTF-8/ASCII 텍스트로 변환했다.
- 현재 `.venv`에서 import 검증된 버전으로 고정했다.
- `llama-index-llms-openrouter`, `llama-index-vector-stores-postgres`, `pandas`, `psycopg2-binary`, `openpyxl` 등을 명시했다.
- PDF 파싱용 `llama-parse`, `llama-index-readers-file`은 이번 step3 xlsx 실행 경로에서는 필수가 아니므로 선택 의존성 주석으로 내렸다.

### backend/requirements_PGVector.txt

이전:

- `requirements.txt`와 동일하게 UTF-16이고 넓은 버전 범위였다.

이후:

- `requirements.txt`와 동일한 방식으로 UTF-8/ASCII 및 검증 버전 고정 상태로 수정했다.

## 설치 및 검증 결과

Python 패키지 설치:

```bash
.venv/bin/python -m pip install -r backend/requirements.txt
```

결과:

- requirements 설치 확인 완료
- 주요 import 확인 완료

검증한 import:

```text
fastapi
uvicorn
dotenv
llama_index.core
llama_index.vector_stores.postgres
llama_index.llms.openrouter
llama_index.llms.ollama
llama_index.embeddings.huggingface
pandas
psycopg2
openpyxl
```

문법 확인:

```bash
.venv/bin/python -m py_compile backend/main.py backend/src/embedding_postgre.py backend/src/prompt_llamaIndex.py
```

결과: 통과

xlsx 로딩/분할 확인:

```text
Found files: ['D12-C1-2-소장.xlsx']
docs=61
nodes=61
```

Ollama 확인:

- `mistral:latest`
- `qwen3:8b`
- `gemma4:12b-it-q4_K_M`

현재 `.env` 기본값은 `mistral:latest`이다.

## pgvector 설치 후 추가 검증

사용자가 다음 패키지를 설치했다.

```bash
sudo apt-get install -y postgresql-16-pgvector
```

이후 `chatbot` DB에 vector extension을 활성화했다.

```bash
PGPASSWORD=chatbot01 psql -h localhost -p 5432 -U chatbot01 -d chatbot -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

결과:

```text
CREATE EXTENSION
```

확인 결과:

```text
extname | extversion
--------+-----------
vector  | 0.6.0
```

## 임베딩 적재 결과

실행:

```bash
cd /home/chopper/workspace/50_AgenticAI/backend/src
../../.venv/bin/python embedding_postgre.py
```

결과:

```text
Found files: ['D12-C1-2-소장.xlsx']
nodes = split(docs) OK
Embedding Postgre Success
```

생성/적재 확인:

```text
public.data_tmp_chatbot_00
row count: 61
```

## 백엔드 실행 결과

실행:

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
../.venv/bin/python main.py
```

결과:

```text
Uvicorn running on http://0.0.0.0:8002
```

API 테스트:

```bash
curl -sS -X POST http://localhost:8002/chat/ \
  -H 'Content-Type: application/json' \
  -d '{"query":"원고는 누구인가요?"}'
```

결과:

```text
HTTP 200 OK
```

응답:

```json
{
  "answer": "The plaintiff in this case is the party who files a lawsuit against the defendants, asserting their claims related to the disputed matter. In this context, the plaintiff is referred to as \"원고\"."
}
```

## 이전 차단점

확인 결과:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

실패 메시지:

```text
extension "vector" is not available
Could not open extension control file "/usr/share/postgresql/16/extension/vector.control": No such file or directory.
```

설치 가능한 패키지는 다음이었다.

```text
postgresql-16-pgvector
```

이 문제는 사용자가 `sudo apt-get install -y postgresql-16-pgvector`를 직접 실행한 뒤 해결되었다.

## pgvector 설치 후 실행 순서

1. 임베딩 적재

```bash
cd /home/chopper/workspace/50_AgenticAI/backend/src
../../.venv/bin/python embedding_postgre.py
```

성공 시 `public.data_tmp_chatbot_00` 테이블이 생성되고 61개 노드가 저장된다.

2. 백엔드 실행

```bash
cd /home/chopper/workspace/50_AgenticAI/backend
../.venv/bin/python main.py
```

백엔드 포트:

```text
http://localhost:8002
```

3. 프론트엔드 실행

```bash
cd /home/chopper/workspace/50_AgenticAI/frontend
npm start
```

프론트엔드:

```text
http://localhost:3000
```

프론트는 이미 `http://localhost:8002/chat`으로 요청한다.

## 결론

코드와 Python 환경은 `step3_postgre` 로컬 직접 실행 기준으로 정리했다.

`postgresql-16-pgvector` 설치 후 `vector` extension 활성화, 임베딩 적재, 백엔드 실행, `/chat/` API 호출까지 성공했다.
