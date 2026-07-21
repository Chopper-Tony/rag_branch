from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import chromadb
from dotenv import load_dotenv
from llama_index.core import Settings, StorageContext, VectorStoreIndex
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.ollama import Ollama
from llama_index.vector_stores.chroma import ChromaVectorStore

# from src.prompt_llamaIndex import prompt
from src.prompt import prompt


load_dotenv()

app = FastAPI()


# 1. LlamaIndex용 Ollama LLM
# llm = Ollama(
#     model="mistral:latest",
#     temperature=0.0,
#     request_timeout=360.0,
# )

llm = Ollama(
    model="mistral:latest",
    temperature=0.0,
    request_timeout=360.0,
    context_window=2048,
    additional_kwargs={
        "num_ctx": 2048,
        "num_predict": 256,
    },
)

# 2. 임베딩 모델
embed_model = HuggingFaceEmbedding(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)

Settings.llm = llm
Settings.embed_model = embed_model


# 3. 기존 ChromaDB 연결
chroma_client = chromadb.PersistentClient(
    path="./vector_store"
)

try:
    chroma_collection = chroma_client.get_collection(
        name="my_collection"
    )
except Exception as exc:
    raise RuntimeError(
        "ChromaDB의 my_collection 컬렉션을 찾지 못했습니다. "
        "먼저 backend/src/embedding.py를 실행하세요."
    ) from exc


# 4. ChromaDB를 LlamaIndex VectorStore로 연결
vector_store = ChromaVectorStore(
    chroma_collection=chroma_collection
)

storage_context = StorageContext.from_defaults(
    vector_store=vector_store
)


# 5. 기존 벡터DB로 LlamaIndex 생성
index = VectorStoreIndex.from_vector_store(
    vector_store=vector_store,
    storage_context=storage_context,
    embed_model=embed_model,
)


# 6. Query Engine 생성
query_engine = index.as_query_engine(
    llm=llm,
    similarity_top_k=5,
    response_mode="compact",
)

# LlamaIndex 프롬프트 교체
query_engine.update_prompts(
    {
        "response_synthesizer:text_qa_template": prompt
    }
)


# 7. CORS
origins = [
    "http://localhost",
    "http://localhost:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 8. React에서 전송하는 데이터 형식
class UserQuery(BaseModel):
    question: str


# 9. 챗봇 API
@app.post("/chat/")
async def chat(query: UserQuery):
    try:
        response = query_engine.query(query.question)

        # LlamaIndex의 Response 객체를 문자열로 변환
        answer = str(response).strip()

        return {
            "answer": answer
        }

    except Exception as exc:
        print(f"LlamaIndex RAG 오류: {exc}")

        raise HTTPException(
            status_code=500,
            detail=str(exc),
        )


# 10. 실행
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )