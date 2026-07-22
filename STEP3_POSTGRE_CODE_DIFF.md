# step3_postgre 코드 변경 diff

작성일: 2026-07-22
브랜치: `step3_postgre`

이 문서는 `step3_postgre` 로컬 실행을 위해 수정한 파일을 `git diff` 형식에 가깝게 정리한 문서다.

## Diff Stat

```text
 backend/main.py                      |  68 +++++++++++++++++++++++++++--------
 backend/requirements.txt             | Bin 1182 -> 687 bytes
 backend/requirements_PGVector.txt    | Bin 1182 -> 687 bytes
 backend/src/embedding_postgre.py     |  36 +++++++++++++++++--
 backend/src/storage/docstore.json    |   2 +-
 backend/src/storage/index_store.json |   2 +-
```

## backend/main.py

```diff
diff --git a/backend/main.py b/backend/main.py
index 1aa4f85..db6d779 100644
--- a/backend/main.py
+++ b/backend/main.py
@@ -5,11 +5,11 @@ from pydantic import BaseModel
 from llama_index.core import VectorStoreIndex, StorageContext
 from llama_index.embeddings.huggingface import HuggingFaceEmbedding
 from llama_index.llms.ollama import Ollama
-from llama_index.llms.openrouter import OpenRouter   # [추가] OpenRouter (main/step2 와 동일)
 
 from src.prompt_llamaIndex import prompt
 from dotenv import load_dotenv
 import os
+import psycopg2
 
 from llama_index.core.schema import NodeWithScore
 from llama_index.core.postprocessor.types import BaseNodePostprocessor
@@ -27,17 +27,57 @@ from typing import Optional
 load_dotenv()
 app = FastAPI()
 
-# llm = Ollama(model="mistral:latest", base_url="http://192.168.1.203:11435", temperature=0.1, request_timeout=360000)
-# llm = Ollama(model="mistral:latest", temperature=0.1, request_timeout=360000)  # 기존: 로컬 Ollama 필요
-# ── [변경] main/step2 처럼 OpenRouter 사용 (키는 .env 의 OPENROUTER_API_KEY) ──
-llm = OpenRouter(
-    api_key=os.getenv("OPENROUTER_API_KEY"),
-    model="openai/gpt-oss-120b:free",
-    # model="deepseek/deepseek-v4-flash",
-    max_tokens=512,
-    temperature=0.2,
-    context_window=8192,
-)
+def ensure_pgvector_available():
+    """Fail fast when the local PostgreSQL server lacks pgvector."""
+    connection = psycopg2.connect(
+        dbname=os.getenv("POSTGRES_DB", "chatbot"),
+        host=os.getenv("POSTGRES_HOST", "localhost"),
+        password=os.getenv("POSTGRES_PASSWORD"),
+        port=os.getenv("DB_PORT", "5432"),
+        user=os.getenv("POSTGRES_USER"),
+    )
+
+    try:
+        with connection:
+            with connection.cursor() as cursor:
+                cursor.execute(
+                    "select exists (select 1 from pg_available_extensions where name = 'vector')"
+                )
+                is_available = cursor.fetchone()[0]
+
+                if not is_available:
+                    raise RuntimeError(
+                        "PostgreSQL pgvector extension is not installed. "
+                        "Install OS package `postgresql-16-pgvector`, then run "
+                        "`CREATE EXTENSION IF NOT EXISTS vector;` in the chatbot DB."
+                    )
+
+                cursor.execute("create extension if not exists vector")
+    finally:
+        connection.close()
+
+
+ensure_pgvector_available()
+
+openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
+
+if openrouter_api_key:
+    from llama_index.llms.openrouter import OpenRouter
+
+    llm = OpenRouter(
+        api_key=openrouter_api_key,
+        model=os.getenv("OPENROUTER_MODEL", "openai/gpt-oss-120b:free"),
+        max_tokens=512,
+        temperature=0.2,
+        context_window=8192,
+    )
+else:
+    llm = Ollama(
+        model=os.getenv("OLLAMA_MODEL", "mistral:latest"),
+        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
+        temperature=0.1,
+        request_timeout=360000,
+    )
 
 # HuggingFaceEmbeddings 초기화
 embed_model = HuggingFaceEmbedding(model_name="sentence-transformers/all-MiniLM-L6-v2")
@@ -45,7 +85,7 @@ embed_model = HuggingFaceEmbedding(model_name="sentence-transformers/all-MiniLM-
 
 # Vector Store
 vector_store = PGVectorStore.from_params(
-    database    = os.getenv("POSTGRES_DB", "hycu_dropout"),     # [변경] 로컬 postgres(.env)
+    database    = os.getenv("POSTGRES_DB", "chatbot"),
     host        = os.getenv("POSTGRES_HOST", "localhost"),
     password    = os.getenv("POSTGRES_PASSWORD"),
     port        = os.getenv("DB_PORT", "5432"),
@@ -149,4 +189,4 @@ if __name__ == "__main__":
     import uvicorn
     # step2 와 동일: 앱 객체로 단일 로드(임베딩 모델+DB 중복 로드 방지). 포트 8002.
     # hot-reload 가 필요하면 CLI:  uvicorn main:app --reload --host 0.0.0.0 --port 8002
-    uvicorn.run(app, host="0.0.0.0", port=8002)
\ No newline at end of file
+    uvicorn.run(app, host="0.0.0.0", port=8002)
```

### main.py 변경 요약

- 이전 `OpenRouter` top-level import를 이후 API 키가 있을 때만 lazy import하도록 수정했다.
- 이전 OpenRouter 단일 경로를 이후 OpenRouter 또는 로컬 Ollama fallback 구조로 수정했다.
- 이전 DB 기본값 `hycu_dropout`을 이후 `chatbot`으로 수정했다.
- 이전 pgvector 미설치 상태에서 늦게 실패하던 구조를 이후 서버 시작 시 즉시 점검하도록 수정했다.

## backend/src/embedding_postgre.py

```diff
diff --git a/backend/src/embedding_postgre.py b/backend/src/embedding_postgre.py
index a7d7aac..5fbc220 100644
--- a/backend/src/embedding_postgre.py
+++ b/backend/src/embedding_postgre.py
@@ -16,6 +16,7 @@ from llama_index.vector_stores.postgres import PGVectorStore
 
 import pandas as pd
 import numpy as np
+import psycopg2
 
 from pathlib import Path
 from datetime import datetime
@@ -108,6 +109,35 @@ def split(docs):
     nodes = indexing.get_nodes_from_documents(docs)                 # Document 객체들을 TextNode 객체로 변환하며 분할
     return nodes
 
+def ensure_pgvector_available():
+    """PostgreSQL 서버에 pgvector 확장이 설치되어 있는지 먼저 확인."""
+    connection = psycopg2.connect(
+        dbname=os.getenv("POSTGRES_DB", "chatbot"),
+        host=os.getenv("POSTGRES_HOST", "localhost"),
+        password=os.getenv("POSTGRES_PASSWORD"),
+        port=os.getenv("DB_PORT", "5432"),
+        user=os.getenv("POSTGRES_USER"),
+    )
+
+    try:
+        with connection:
+            with connection.cursor() as cursor:
+                cursor.execute(
+                    "select exists (select 1 from pg_available_extensions where name = 'vector')"
+                )
+                is_available = cursor.fetchone()[0]
+
+                if not is_available:
+                    raise RuntimeError(
+                        "PostgreSQL pgvector extension is not installed. "
+                        "Install OS package `postgresql-16-pgvector`, then run "
+                        "`CREATE EXTENSION IF NOT EXISTS vector;` in the chatbot DB."
+                    )
+
+                cursor.execute("create extension if not exists vector")
+    finally:
+        connection.close()
+
 def is_doc(obj):
     if isinstance(obj, Document):       # vector_index  pdf 파일 대상.
         return True
@@ -118,7 +148,7 @@ def is_doc(obj):
 def create_index(docs, schema_name="public", table_name="tmp"):
     """PostgreSQL 벡터 저장소 생성 및 문서 인덱싱"""
     vector_store = PGVectorStore.from_params(   # PostgreSQL 벡터 저장소 설정
-        database    = os.getenv("POSTGRES_DB", "hycu_dropout"),     # [변경] 로컬 postgres(.env)
+        database    = os.getenv("POSTGRES_DB", "chatbot"),
         host        = os.getenv("POSTGRES_HOST", "localhost"),
         password    = os.getenv("POSTGRES_PASSWORD"),
         port        = os.getenv("DB_PORT", "5432"),
@@ -156,6 +186,7 @@ def create_index(docs, schema_name="public", table_name="tmp"):
         return None
 if __name__ == "__main__":
     try:
+        ensure_pgvector_available()
         file_path = Path("../data").resolve()
         docs = load_files(file_path)            # file을 parsing 한 docs로 변환
         nodes = split(docs)                     # parsing 한 docs를 split
@@ -169,5 +200,6 @@ if __name__ == "__main__":
 
     except Exception as e:
         print("Embedding Postgre create_vector_store Exception:", str(e))
+        raise
 
-     
\ No newline at end of file
+     
```

### embedding_postgre.py 변경 요약

- 이전 DB 기본값 `hycu_dropout`을 이후 `chatbot`으로 수정했다.
- 이전 pgvector 미설치 상태에서도 임베딩 생성 후 실패하던 구조를 이후 시작 직후 pgvector 사전 점검 구조로 수정했다.
- 이전 실패해도 정상 종료처럼 보일 수 있던 구조를 이후 예외를 다시 raise해서 실패 상태를 명확히 하도록 수정했다.

## backend/requirements.txt

원본 파일은 UTF-16이라 `git diff --text` 출력이 깨져 보인다. 수정 후 파일은 pip가 바로 읽을 수 있는 ASCII/UTF-8 텍스트다.

```diff
diff --git a/backend/requirements.txt b/backend/requirements.txt
index d02efa5..14430f6 100644
--- a/backend/requirements.txt
+++ b/backend/requirements.txt
@@
-# UTF-16 encoded requirements with broad >= ranges
+# Core Dependencies
+llama-index-core==0.14.23
+llama-index-embeddings-huggingface==0.7.0
+llama-index-llms-ollama==0.10.1
+llama-index-llms-openrouter==0.5.1
+llama-index-vector-stores-postgres==0.8.1
+
+# Optional PDF parsing dependencies. step3_postgre uses xlsx input by default.
+# llama-index-readers-file==0.4.0
+# llama-parse>=0.1.0
+
+# FastAPI and Web
+fastapi==0.139.0
+uvicorn==0.51.0
+python-dotenv==1.2.2
+
+# Database
+sqlalchemy==2.0.51
+psycopg2-binary==2.9.12
+pydantic==2.13.4
+
+# Data Processing
+pandas==3.0.3
+numpy==2.5.1
+
+# Machine Learning
+sentence-transformers==5.6.0
+transformers==5.14.0
+torch==2.13.0
+
+# Utilities
+python-multipart==0.0.32
+typing-extensions==4.16.0
+openpyxl==3.1.5
```

### requirements.txt 변경 요약

- 이전 UTF-16 인코딩을 이후 ASCII/UTF-8 텍스트로 수정했다.
- 이전 넓은 `>=` 버전 범위를 이후 현재 실행 검증된 버전 고정으로 수정했다.
- 이전 누락되어 있던 `llama-index-llms-openrouter`, `llama-index-vector-stores-postgres`, `psycopg2-binary`, `pandas`, `openpyxl`을 명시했다.
- 이전 PDF 파싱 의존성을 기본 설치 대상으로 두던 구조를 이후 xlsx 실습 기준 선택 의존성 주석으로 수정했다.

## backend/requirements_PGVector.txt

`backend/requirements_PGVector.txt`는 `backend/requirements.txt`와 동일한 내용으로 정리했다.

```diff
diff --git a/backend/requirements_PGVector.txt b/backend/requirements_PGVector.txt
index d02efa5..14430f6 100644
--- a/backend/requirements_PGVector.txt
+++ b/backend/requirements_PGVector.txt
@@
-# UTF-16 encoded requirements with broad >= ranges
+# Same verified dependency set as backend/requirements.txt
```

## backend/src/storage/docstore.json

임베딩 적재 실행 중 LlamaIndex storage 메타데이터가 갱신됐다.

```diff
diff --git a/backend/src/storage/docstore.json b/backend/src/storage/docstore.json
index a747811..9e26dfe 100644
--- a/backend/src/storage/docstore.json
+++ b/backend/src/storage/docstore.json
@@ -1 +1 @@
-{"docstore/metadata": {...}}
+{}
```

## backend/src/storage/index_store.json

임베딩 적재 실행 중 LlamaIndex index id가 새로 생성됐다.

```diff
diff --git a/backend/src/storage/index_store.json b/backend/src/storage/index_store.json
index f688c5f..7f84b80 100644
--- a/backend/src/storage/index_store.json
+++ b/backend/src/storage/index_store.json
@@ -1 +1 @@
-{"index_store/data": {"e870464a-c05b-442e-af4e-345f8cd2933e": {...}}}
+{"index_store/data": {"5bffb148-16f1-4432-a44b-5e87c88788b8": {...}}}
```

## backend/.env

`backend/.env`는 gitignore 대상이라 `git diff`에는 나오지 않는다. 로컬 실행용으로 아래 형태로 정리했다.

```diff
diff --git a/backend/.env b/backend/.env
--- a/backend/.env
+++ b/backend/.env
@@
-OPENAI_API_KEY=...
-POSTGRESQL_CONNECTION_STRING="postgresql://..."
+POSTGRES_DB=chatbot
+POSTGRES_HOST=localhost
+POSTGRES_USER=chatbot01
+POSTGRES_PASSWORD=chatbot01
+DB_PORT=5432
+
+OPENROUTER_API_KEY=
+OPENROUTER_MODEL=openai/gpt-oss-120b:free
+
+OLLAMA_MODEL=mistral:latest
+OLLAMA_BASE_URL=http://localhost:11434
```

## 실행 검증 결과

```text
CREATE EXTENSION
vector extension version: 0.6.0
Embedding Postgre Success
public.data_tmp_chatbot_00 row count: 61
backend: http://localhost:8002
/chat/ API: HTTP 200 OK
```
