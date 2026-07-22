from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

from typing import Any, Dict, List, Optional
import logging
import os
import uuid

load_dotenv()
app = FastAPI()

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

class UserQuery(BaseModel):
    question: Optional[str] = None
    messages: Optional[List[Dict[str, Any]]] = None
    conversation_id: Optional[str] = None
    current_step: Optional[str] = None
    debug: Optional[bool] = False
    deep_thinking_mode: Optional[bool] = False
    search_before_planning: Optional[bool] = False


# Configure logging
logger = logging.getLogger("03_langmanus/geon_woonjin")
logging.basicConfig(
    format='%(asctime)s %(levelname)s:%(message)s',level=logging.DEBUG,datefmt='%m/%d/%Y %I:%M:%S',
)

USE_AGENT_WORKFLOW = os.getenv("USE_AGENT_WORKFLOW", "false").lower() in {"1", "true", "yes", "on"}
graph = None


def get_graph():
    global graph
    if graph is None:
        from src.graph import build_graph

        graph = build_graph()
    return graph


def detect_intent(question: str) -> str:
    normalized = question.strip().lower()
    if any(keyword in normalized for keyword in ["수업진도", "진도", "학습진도", "학습 진도"]):
        return "CLASS_PROGRESS"
    if any(keyword in normalized for keyword in ["안녕", "hello", "hi"]):
        return "GREETING"
    return "GENERAL"


def default_answer(question: str) -> str:
    intent = detect_intent(question)
    if intent == "CLASS_PROGRESS":
        return (
            "안녕하세요 학습지 챗봇입니다.\n"
            "자녀분 수업진도를 체크하려고 하시는군요? "
            "우선 자녀분 아이디나 학교/학년/이름을 말씀해 주실 수 있나요?"
        )
    if intent == "GREETING":
        return "안녕하세요 학습지 챗봇입니다. 무엇을 도와드릴까요?"
    return "문의 내용을 확인했습니다. 조금 더 구체적으로 말씀해 주시면 안내해드리겠습니다."


def normalize_answer(question: str, answer: str) -> str:
    answer = (answer or "").strip()
    if not answer:
        return default_answer(question)

    lower_answer = answer.lower()
    bad_patterns = [
        "sample conversation",
        "current_time:",
        "user_class_tool",
        "assistant:**",
    ]
    if any(pattern in lower_answer for pattern in bad_patterns):
        return default_answer(question)

    return answer


def extract_question(query: UserQuery) -> str:
    if query.question:
        return query.question.strip()

    if query.messages:
        for message in reversed(query.messages):
            if message.get("role") == "user" and message.get("content"):
                return str(message["content"]).strip()

    return ""


def run_agent_workflow(user_input: str, debug: bool = False):
    """Run the agent workflow with the given user input.

    Args:
        user_input: The user's query or request
        debug: If True, enables debug level logging

    Returns:
        The final state after the workflow completes
    """
    if not user_input:
        raise ValueError("Input could not be empty")

    if debug:
        logger.setLevel(logging.DEBUG)

    from src.config import TEAM_MEMBERS

    logger.info(f"Starting workflow with user input: {user_input}")
    result = get_graph().invoke(
        {
            # Constants
            "TEAM_MEMBERS": TEAM_MEMBERS,
            # Runtime Variables
            "messages": [{"role": "user", "content": user_input}],
            "deep_thinking_mode": True,
            "search_before_planning": False,
        }
    )
    logger.debug(f"Final workflow state: {result}")
    logger.info("Workflow completed successfully")
    return result
  
@app.post("/chat/")
@app.post("/chat")
async def chat(query: UserQuery):
    conversation_id = query.conversation_id or str(uuid.uuid4())
    question = extract_question(query)
    if not question:
        return {
            "answer": "질문 내용을 입력해 주세요.",
            "response": "질문 내용을 입력해 주세요.",
            "conversation_id": conversation_id,
            "intent": "EMPTY",
            "current_step": query.current_step,
            "is_reset": False,
            "context": {},
        }

    try:
        if USE_AGENT_WORKFLOW:
            result = run_agent_workflow(question)
            messages = result.get("messages", [])
            last_message = messages[-1] if messages else None
            answer_text = last_message.content if last_message and hasattr(last_message, "content") else ""
        else:
            answer_text = default_answer(question)

        answer_text = normalize_answer(question, answer_text)

        print(" --------> answer_text : ", answer_text)
        return {
            "answer": answer_text,
            "response": answer_text,
            "conversation_id": conversation_id,
            "intent": detect_intent(question),
            "current_step": query.current_step,
            "is_reset": False,
            "context": {},
        }            
        
    except Exception as e:
        logger.exception("chat failed")
        return {
            "answer": default_answer(question),
            "response": default_answer(question),
            "conversation_id": conversation_id,
            "intent": detect_intent(question),
            "current_step": query.current_step,
            "is_reset": False,
            "context": {"error": str(e)},
        }
    
