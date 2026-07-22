from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

from typing import Any, Dict, List, Optional
import logging
import os
import re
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
conversation_contexts: Dict[str, Dict[str, Any]] = {}
CLASS_PROGRESS_KEYWORDS = ("수업진도", "진도", "학습진도", "학습 진도", "수업정보", "수업 정보")


def get_graph():
    global graph
    if graph is None:
        from src.graph import build_graph

        graph = build_graph()
    return graph


def detect_intent(question: str) -> str:
    normalized = question.strip().lower()
    if any(keyword in normalized for keyword in CLASS_PROGRESS_KEYWORDS):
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
        "class_progress_tool",
        "assistant:**",
        "planner agent",
        "learning zone",
        "handoff_to_planner",
        "action input",
    ]
    if any(pattern in lower_answer for pattern in bad_patterns):
        return default_answer(question)

    korean_chars = len(re.findall(r"[가-힣]", answer))
    english_chars = len(re.findall(r"[A-Za-z]", answer))
    if korean_chars == 0 and english_chars > 20:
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


def user_message_contents(query: UserQuery) -> List[str]:
    if not query.messages:
        return []
    return [
        str(message["content"]).strip()
        for message in query.messages
        if message.get("role") == "user" and message.get("content")
    ]


def extract_student_info(text: str) -> Dict[str, Any]:
    info: Dict[str, Any] = {}
    normalized = text.replace("：", ":")

    name_match = re.search(r"(?:이름|학생\s*이름|자녀\s*이름)\s*[:은는]?\s*([가-힣]{2,5})", normalized)
    if name_match:
        candidate = name_match.group(1)
        if candidate not in {"딸의", "아들의", "자녀의"}:
            info["user_name"] = candidate

    school_match = re.search(r"([가-힣A-Za-z0-9]+(?:초등학교|초교))", normalized)
    if school_match:
        info["user_school"] = school_match.group(1)

    grade_match = re.search(r"([1-6])\s*학년", normalized)
    if grade_match:
        info["user_grade"] = int(grade_match.group(1))

    # "송혜교, 쌍문초등학교, 6학년" 또는 "송혜교 쌍문초등학교" 같은 입력 보강.
    if "user_name" not in info and ("user_school" in info or "학년" in normalized):
        school = info.get("user_school")
        if "," in normalized:
            first_part = normalized.split(",", 1)[0].strip()
            if re.fullmatch(r"[가-힣]{2,5}", first_part):
                info["user_name"] = first_part
        elif school:
            before_school = normalized.split(str(school), 1)[0].strip()
            tokens = re.findall(r"[가-힣]{2,5}", before_school)
            if tokens:
                info["user_name"] = tokens[-1]

    return info


def build_progress_context(query: UserQuery, conversation_id: str, question: str) -> Dict[str, Any]:
    context = dict(conversation_contexts.get(conversation_id, {}))
    messages = user_message_contents(query)
    if question and question not in messages:
        messages.append(question)

    progress_requested = bool(context.get("progress_requested"))
    for content in messages:
        if any(keyword in content for keyword in CLASS_PROGRESS_KEYWORDS):
            progress_requested = True
        context.update(extract_student_info(content))

    context["progress_requested"] = progress_requested
    conversation_contexts[conversation_id] = context
    return context


def query_class_rows(context: Dict[str, Any]) -> List[Dict[str, Any]]:
    from src.tools import db_sql
    import psycopg
    from psycopg.rows import dict_row

    db_config = os.environ["POSTGRESQL_CONNECTION_STRING"]
    user_name = context["user_name"]
    user_school = context["user_school"]
    user_grade = context.get("user_grade")

    if user_grade:
        sql = db_sql.select_class_info
        params = (user_name, user_school, user_grade)
    else:
        sql = """
            SELECT * FROM graywhale.wj_members wjm
            INNER JOIN graywhale.wj_members_progress wjmp on wjm.user_id = wjmp.user_id
            WHERE user_name = %s
            and user_school = %s
            ORDER BY user_grade, subject_name
        """
        params = (user_name, user_school)

    with psycopg.connect(db_config) as conn:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()


def format_row_progress(row: Dict[str, Any]) -> str:
    progress_keys = [
        key
        for key in row.keys()
        if any(token in key.lower() for token in ("progress", "chapter", "unit", "lesson", "rate", "step"))
        and row.get(key) not in (None, "")
    ]
    if progress_keys:
        return ", ".join(f"{key}: {row[key]}" for key in progress_keys[:4])
    return "진도 상세 컬럼을 확인하려면 수업명을 선택해 주세요."


def format_class_rows(context: Dict[str, Any], rows: List[Dict[str, Any]]) -> str:
    user_name = context.get("user_name")
    user_school = context.get("user_school")
    grade = context.get("user_grade")
    grade_text = f" {grade}학년" if grade else ""

    if not rows:
        return (
            f"{user_name} 학생({user_school}{grade_text})의 등록된 수업 정보를 찾지 못했습니다.\n"
            "이름, 학교, 학년이 정확한지 다시 확인해 주세요."
        )

    lines = [
        f"{user_name} 학생({user_school}{grade_text})의 수업 정보를 확인했습니다."
    ]
    for index, row in enumerate(rows, start=1):
        subject = row.get("subject_name") or row.get("class_name") or "수업명 없음"
        subject_id = row.get("subject_id") or row.get("class_id")
        grade_value = row.get("user_grade")
        label = f"{index}. {subject}"
        if subject_id:
            label += f" (수업번호: {subject_id})"
        if grade_value and not grade:
            label += f" / {grade_value}학년"
        lines.append(label)
        lines.append(f"   진도: {format_row_progress(row)}")

    return "\n".join(lines)


def deterministic_progress_answer(context: Dict[str, Any]) -> Optional[str]:
    if not context.get("progress_requested"):
        return None

    missing = []
    if not context.get("user_name"):
        missing.append("자녀 이름")
    if not context.get("user_school"):
        missing.append("학교")

    if missing:
        return (
            "안녕하세요 학습지 챗봇입니다.\n"
            f"자녀분 수업진도를 확인하려면 {', '.join(missing)}를 알려주세요."
        )

    try:
        rows = query_class_rows(context)
        return format_class_rows(context, rows)
    except Exception as exc:
        logger.exception("deterministic progress lookup failed")
        return (
            "자녀 정보는 확인했지만 수업진도 DB 조회 중 오류가 발생했습니다.\n"
            f"이름: {context.get('user_name')}, 학교: {context.get('user_school')}, "
            f"학년: {context.get('user_grade') or '미입력'}\n"
            f"오류: {exc}"
        )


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
        progress_context = build_progress_context(query, conversation_id, question)
        progress_answer = deterministic_progress_answer(progress_context)
        if progress_answer:
            print(" --------> answer_text : ", progress_answer)
            return {
                "answer": progress_answer,
                "response": progress_answer,
                "conversation_id": conversation_id,
                "intent": "CLASS_PROGRESS",
                "current_step": query.current_step,
                "is_reset": False,
                "context": progress_context,
            }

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
            "context": progress_context,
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
    
