# Завдання 2: ReAct-агент у LangGraph з циклом LLM -> tools -> LLM,
# Structured Outputs та інтегрованими захисними механізмами.

import operator
import os
import time
from typing import Annotated, Literal, TypedDict

from langchain.agents import AgentState
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

from logger import V_Logger
from safety import V_ExecutionGuard, V_SafetyConfig
from tools import ALL_TOOLS


# Structured Output схема (Завдання 2)
class V_AgentFinalResponse(BaseModel):
    """Структурована фінальна відповідь агента."""
    answer: str = Field(description="Чітка, структурована відповідь українською мовою на запит користувача.")
    confidence: float = Field(ge=0.0, le=1.0, description="Рівень впевненості у відповіді від 0.0 до 1.0.")
    sources: list[str] = Field(
        default_factory=list,
        description="Список назв інструментів (tools), які були використані для формування відповіді.",
    )


#  State графа
class V_AgentState(TypedDict):
    messages: Annotated[list, operator.add]
    step_count: int
    stop_reason: str | None
    structured_response: dict | None


SYSTEM_PROMPT = (
    "Ти - Senior Game Analytics & LiveOps асистент. "
    "Для будь-яких цифр, метрик retention, розрахунків ROAS/LTV, воронок рівнів чи рекламних показників "
    "ОБОВ'ЯЗКОВО використовуй доступні інструменти (tools). Не вигадуй дані. "
    "Відповідай українською мовою, лаконічно та по суті."
)


# LLM provider: підтримує Gemini (за замовчуванням) або локальну Ollama.
def build_llm():
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()

    if provider == "ollama":
        from langchain_ollama import ChatOllama
        model_name = os.getenv("OLLAMA_MODEL", "qwen3:8b")
        return ChatOllama(model=model_name, temperature=0.1)

    if provider == "openrouter":
        from langchain_openai import ChatOpenAI
        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("Не задано OPENROUTER_API_KEY у змінних середовища.")
        model_name = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash")
        return ChatOpenAI(
            model=model_name,
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=0.1,
        )

    # За замовчуванням: Google Gemini
    from langchain_google_genai import ChatGoogleGenerativeAI
    model_name = os.getenv("MODEL", "gemini-2.5-flash")
    # Для моделей Gemini 3.x залишаємо temperature=1.0 згідно з рекомендаціями
    temp = 1.0 if "gemini-3" in model_name else 0.1
    return ChatGoogleGenerativeAI(model=model_name, temperature=temp)


# Створює та компілює LangGraph ReAct-агента.
def create_react_agent(
    safety_config: V_SafetyConfig | None = None,
    logger: V_Logger | None = None,
):
    config = safety_config or V_SafetyConfig()
    guard = V_ExecutionGuard(config)
    traj_logger = logger or V_Logger()

    llm = build_llm()
    llm_with_tools = llm.bind_tools(ALL_TOOLS)
    structured_llm = llm.with_structured_output(V_AgentFinalResponse)
    tool_node = ToolNode(ALL_TOOLS)

    # Вузол 1: Agent (LLM)
    def agent_node(state: V_AgentState) -> dict:
        t0 = time.monotonic()
        step = state.get("step_count", 0)
        last_input = state["messages"][-1].content if state["messages"] else ""

        # 1. Перевірка timeout
        if guard.is_timeout():
            msg = f"Перевищено тайм-аут виконання ({config.timeout_seconds}с). Повертаю частковий результат."
            traj_logger.log_step(step, "agent", str(last_input), msg, duration_ms=0)
            return {
                "messages": [AIMessage(content=msg)],
                "step_count": step,
                "stop_reason": "timeout",
            }

        # 2. Перевірка max_steps
        if guard.is_max_steps(step):
            msg = f"Досягнуто ліміт кроків ({config.max_steps}). Часткова відповідь: оброблено {step} кроків."
            traj_logger.log_step(step, "agent", str(last_input), msg, duration_ms=0)
            return {
                "messages": [AIMessage(content=msg)],
                "step_count": step,
                "stop_reason": "max_steps",
            }

        # 3. Виклик LLM
        response = llm_with_tools.invoke(state["messages"])
        duration = int((time.monotonic() - t0) * 1000)
        tool_calls = getattr(response, "tool_calls", []) or []

        # 4. Перевірка зациклення (LoopDetector)
        for tc in tool_calls:
            if guard.loop_detector.check(tc["name"], tc.get("args", {})):
                msg = f"Виявлено зациклення: інструмент '{tc['name']}' викликається повторно з тими самими аргументами."
                traj_logger.log_step(step + 1, "agent", str(last_input), msg, tool_calls=tool_calls, duration_ms=duration)
                return {
                    "messages": [AIMessage(content=msg)],
                    "step_count": step + 1,
                    "stop_reason": "loop_detected",
                }

        traj_logger.log_step(
            step + 1,
            "agent",
            str(last_input),
            str(response.content) or f"tool_calls: {[t['name'] for t in tool_calls]}",
            tool_calls=tool_calls,
            duration_ms=duration,
        )
        return {
            "messages": [response],
            "step_count": step + 1,
            "stop_reason": None,
        }

    # Вузол 2: Tools (обгортка з логуванням)
    def logged_tools_node(state: V_AgentState) -> dict:
        t0 = time.monotonic()
        last_msg = state["messages"][-1]
        tool_calls = getattr(last_msg, "tool_calls", []) or []
        result = tool_node.invoke(state)
        duration = int((time.monotonic() - t0) * 1000)

        outputs = [m.content for m in result.get("messages", [])]
        traj_logger.log_step(
            state.get("step_count", 0),
            "tools",
            str([{"name": t["name"], "args": t.get("args", {})} for t in tool_calls]),
            " | ".join(outputs),
            tool_calls=tool_calls,
            duration_ms=duration,
        )
        return result

    # Вузол 3: Formatter (Structured Outputs)
    def formatter_node(state: V_AgentState) -> dict:
        t0 = time.monotonic()
        used_tools = sorted({
            tc["name"]
            for msg in state["messages"]
            if hasattr(msg, "tool_calls") and msg.tool_calls
            for tc in msg.tool_calls
        })
        raw_answer = state["messages"][-1].content

        prompt = (
            f"Сформуй структуровану відповідь на основі тексту нижче.\n"
            f"Використані інструменти: {used_tools}.\n"
            f"Причина зупинки (якщо була): {state.get('stop_reason')}.\n\n"
            f"Текст відповіді:\n{raw_answer}"
        )
        try:
            structured: V_AgentFinalResponse = structured_llm.invoke(prompt)
            structured_dict = structured.model_dump()
        except Exception:
            # Fallback, якщо модель не змогла повернути валідний JSON
            structured_dict = V_AgentFinalResponse(
                answer=str(raw_answer),
                confidence=0.5 if state.get("stop_reason") else 0.8,
                sources=used_tools,
            ).model_dump()

        duration = int((time.monotonic() - t0) * 1000)
        traj_logger.log_step(
            state.get("step_count", 0),
            "formatter",
            str(raw_answer),
            str(structured_dict),
            duration_ms=duration,
        )
        return {"structured_response": structured_dict}

    # Router (Conditional Edge)
    def should_continue(state: V_AgentState) -> Literal["tools", "formatter"]:
        if state.get("stop_reason"):
            return "formatter"
        last_msg = state["messages"][-1]
        if hasattr(last_msg, "tool_calls") and last_msg.tool_calls:
            return "tools"
        return "formatter"

    # Граф станів агента
    graph = StateGraph(V_AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", logged_tools_node)
    graph.add_node("formatter", formatter_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", should_continue)
    graph.add_edge("tools", "agent")
    graph.add_edge("formatter", END)

    app = graph.compile()
    return app, guard, traj_logger

# Запуск агента з початковим запитом користувача
def run_query(app, guard: V_ExecutionGuard, query: str) -> dict:
    guard.reset()
    return app.invoke({
        "messages": [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=query),
        ],
        "step_count": 0,
        "stop_reason": None,
        "structured_response": None,
    })