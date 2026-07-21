import os
import shutil
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from llama_index.core import Document, Settings, StorageContext, VectorStoreIndex
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore


load_dotenv()


def main() -> None:
    data_directory = Path("../data")
    vector_directory = Path("../vector_store")

    pdf_files = list(data_directory.glob("*.pdf"))

    if not pdf_files:
        raise FileNotFoundError(
            f"PDF 파일을 찾지 못했습니다: {data_directory.resolve()}"
        )

    # 기존 벡터DB 삭제
    if vector_directory.exists():
        shutil.rmtree(vector_directory)
        print(f"기존 벡터 스토어 삭제됨: {vector_directory}")

    # 임베딩 모델
    embed_model = HuggingFaceEmbedding(
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    )

    Settings.embed_model = embed_model

    # LangChain 텍스트 분할기
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=300,
        chunk_overlap=50,
        length_function=len,
        is_separator_regex=False,
    )

    # ChromaDB
    chroma_client = chromadb.PersistentClient(
        path=str(vector_directory)
    )

    chroma_collection = chroma_client.get_or_create_collection(
        name="my_collection"
    )

    vector_store = ChromaVectorStore(
        chroma_collection=chroma_collection
    )

    storage_context = StorageContext.from_defaults(
        vector_store=vector_store
    )

    llama_documents = []

    for pdf_file in pdf_files:
        print(f"PDF 처리 중: {pdf_file.name}")

        # PyPDFLoader로 페이지별 텍스트 추출
        loader = PyPDFLoader(str(pdf_file))
        pages = loader.load()

        for page in pages:
            text = page.page_content.strip()

            if not text:
                continue

            # LangChain splitter로 청크 분할
            chunks = text_splitter.split_text(text)

            for chunk in chunks:
                if not chunk.strip():
                    continue

                llama_documents.append(
                    Document(
                        text=chunk,
                        metadata={
                            "file_name": pdf_file.name,
                            "file_path": str(pdf_file),
                            "page": page.metadata.get("page"),
                        },
                    )
                )

    if not llama_documents:
        raise RuntimeError("PDF에서 추출된 텍스트가 없습니다.")

    print(f"생성된 청크 수: {len(llama_documents)}")

    index = VectorStoreIndex.from_documents(
        llama_documents,
        storage_context=storage_context,
        embed_model=embed_model,
        show_progress=True,
    )

    index.storage_context.persist(
        persist_dir=str(vector_directory)
    )

    print("LlamaIndex 벡터DB 생성 완료")


if __name__ == "__main__":
    main()