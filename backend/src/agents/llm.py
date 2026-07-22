from langchain_openai import ChatOpenAI
from langchain_deepseek import ChatDeepSeek
from langchain_ollama import ChatOllama                         # ModuleNotFoundError: No module named 'langchain_ollama' 
from typing import Optional
import os

from src.config import (
    REASONING_MODEL,
    REASONING_BASE_URL,
    REASONING_API_KEY,
    BASIC_MODEL,
    BASIC_BASE_URL,
    BASIC_API_KEY,
    VL_MODEL,
    VL_BASE_URL,
    VL_API_KEY,
)
from src.config.agents import LLMType


def create_openai_llm(
    model: str,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    temperature: float = 0.0,
    **kwargs,
) -> ChatOpenAI:
    """
    Create a ChatOpenAI instance with the specified configuration
    """
    # Only include base_url in the arguments if it's not None or empty
    llm_kwargs = {"model": model, "temperature": temperature, **kwargs}

    if base_url:  # This will handle None or empty string
        llm_kwargs["base_url"] = base_url

    if api_key:  # This will handle None or empty string
        llm_kwargs["api_key"] = api_key

    return ChatOpenAI(**llm_kwargs)


def create_deepseek_llm(
    model: str,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    temperature: float = 0.0,
    **kwargs,
) -> ChatDeepSeek:
    """
    Create a ChatDeepSeek instance with the specified configuration
    """
    # Only include base_url in the arguments if it's not None or empty
    llm_kwargs = {"model": model, "temperature": temperature, **kwargs}

    if base_url:  # This will handle None or empty string
        llm_kwargs["api_base"] = base_url

    if api_key:  # This will handle None or empty string
        llm_kwargs["api_key"] = api_key

    return ChatDeepSeek(**llm_kwargs)


# Cache for LLM instances
_llm_cache: dict[LLMType, ChatOpenAI | ChatDeepSeek | ChatOllama] = {}


def _ollama_kwargs(format: Optional[str] = None) -> dict:
    kwargs = {
        "model": os.getenv("OLLAMA_MODEL", "qwen3:8b"),
        "temperature": float(os.getenv("OLLAMA_TEMPERATURE", "0")),
        "base_url": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
    }

    num_predict = os.getenv("OLLAMA_NUM_PREDICT")
    if num_predict:
        kwargs["num_predict"] = int(num_predict)

    keep_alive = os.getenv("OLLAMA_KEEP_ALIVE")
    if keep_alive:
        kwargs["keep_alive"] = keep_alive

    if format:
        kwargs["format"] = format

    return kwargs


def get_llm_by_type(llm_type: LLMType) -> ChatOpenAI | ChatDeepSeek | ChatOllama:
    """
    Get LLM instance by type. Returns cached instance if available.
    """
    if llm_type in _llm_cache:
        return _llm_cache[llm_type]
    if llm_type == "reasoning":
        # llm = create_deepseek_llm(
        #     model=REASONING_MODEL,
        #     base_url=REASONING_BASE_URL,
        #     api_key=REASONING_API_KEY,
        # )     
        llm = ChatOllama(**_ollama_kwargs())
        # print(type(llm))
    elif llm_type == "supervisor":
        llm = ChatOllama(**_ollama_kwargs(format="json"))
    elif llm_type == "basic":
        llm = ChatOllama(**_ollama_kwargs())
        # llm = ChatOllama(model="qwq:latest", temperature=0)
        # print(type(llm))
        # llm = create_openai_llm(
        #     model=BASIC_MODEL,
        #     base_url=BASIC_BASE_URL,
        #     api_key=BASIC_API_KEY,
        # )
    elif llm_type == "vision":
        # llm = create_openai_llm(
        #     model=VL_MODEL,
        #     base_url=VL_BASE_URL,
        #     api_key=VL_API_KEY,
        # )
        llm = ChatOllama(**_ollama_kwargs())
        # llm = ChatOllama(model="mistral-small:latest", temperature=0, base_url = "http://192.168.1.203:11434")
    else:
        raise ValueError(f"Unknown LLM type: {llm_type}")

    _llm_cache[llm_type] = llm
    return llm


# Initialize LLMs for different purposes - now these will be cached
reasoning_llm = get_llm_by_type("reasoning")
basic_llm = get_llm_by_type("basic")
vl_llm = get_llm_by_type("vision")


if __name__ == "__main__":
    # stream = reasoning_llm.stream("what is mcp?")
    # full_response = ""
    # for chunk in stream:
    #     full_response += chunk.content
    print("__main__")

    # basic_llm.invoke("Hello")
    # vl_llm.invoke("Hello")
