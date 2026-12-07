from collections.abc import Callable
from dataclasses import dataclass
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from ..actor import Actor
from ..training_plans import PlanOverlap
from .report import draft_report
from .schemas import CoachDraft, CoachExtraction, CoachRequirements


class CoachState(TypedDict, total=False):
    update: dict
    user_text: str | None
    pending_clarifications: list[str]
    retrieval_query: str | None
    requirements: dict
    missing: list[str]
    profile: dict
    training_history: list[dict]
    evidence: list[dict]
    plan_draft: dict | None
    draft_version: int
    generation_attempts: int
    generation_error: dict | None
    status: str
    message: str
    review_decision: dict | None
    saved_plan_id: int | None
    saved_record_id: int | None
    operation: str
    record_fields: dict
    record_pending: list[str]
    record_draft: dict | None
    session_candidates: list[dict]
    tool_trace: list[dict]
    generation_input: dict | None
    actual_history: list[dict]
    turn_request: str | None


@dataclass(frozen=True)
class CoachTools:
    get_my_profile: Callable[[Actor], dict]
    get_my_training_history: Callable[[Actor], list[dict]]
    search_dance_knowledge: Callable[[str], list[dict]]


QUESTIONS = {
    "dance_style": "你想練哪一種舞？",
    "goal": "這七天想改善什麼？",
    "level": "目前程度是初學、中階還是進階？",
    "start_date": "計畫從哪一天開始？",
    "sessions_per_week": "這七天打算練幾次？",
    "minutes_per_session": "每次可以練幾分鐘？",
}


def build_coach_graph(
    tools: CoachTools,
    generate: Callable[[dict, str | None], object],
    extract: Callable[[str, dict], object] | None = None,
    *,
    checkpointer=None,
    save=None,
    select_reads=None,
    report_extract=None,
    session_details=None,
):
    def intake(state: CoachState):
        reset = {
            "update": {}, "user_text": None, "plan_draft": None, "profile": {},
            "training_history": [], "evidence": [], "retrieval_query": None,
            "generation_attempts": 0, "generation_error": None,
            "review_decision": None, "saved_plan_id": None, "saved_record_id": None,
            "record_draft": None, "tool_trace": [], "generation_input": None,
            "actual_history": [], "session_candidates": [], "turn_request": state.get("user_text"),
        }
        if state.get("operation") == "record":
            if report_extract is None:
                return {**reset, "status": "extraction_error", "message": "回報功能未設定。"}
            return {**reset, "user_text": state.get("user_text"), "status": "ready"}
        reset.update({
            "record_fields": {}, "record_pending": [],
        })
        if select_reads is not None:
            reset["user_text"] = state.get("user_text")
        prior = state.get("requirements", {})
        pending = set(state.get("pending_clarifications", []))
        raw = state.get("update", {})
        user_text = state.get("user_text")
        if user_text is not None:
            if not user_text.strip() or len(user_text) > 2000:
                return {**reset, "status": "invalid_input", "message": "請輸入 1 到 2000 字。", "missing": []}
            if extract is None:
                return {**reset, "status": "extraction_error", "message": "目前無法擷取文字需求。", "missing": []}
            try:
                extraction = CoachExtraction.model_validate(extract(user_text, prior))
            except Exception:
                return {**reset, "status": "extraction_error", "message": "無法確認文字需求，請重新說明。", "missing": []}
            raw = extraction.update.model_dump(exclude_unset=True)
            pending.update(extraction.ambiguous)
            if not raw and not extraction.ambiguous and not extraction.plan_requested and not pending and all(
                prior.get(key) for key in QUESTIONS
            ):
                return {**reset, "status": "needs_input", "message": "請說明要修改的計畫需求。", "missing": []}

        try:
            update = CoachRequirements.model_validate(raw).model_dump(exclude_unset=True)
            requirements = CoachRequirements.model_validate({**prior, **update}).model_dump(mode="json")
        except ValueError:
            return {**reset, "status": "invalid_input", "message": "請檢查輸入的需求欄位。", "missing": []}
        pending.difference_update(update)
        missing = [key for key in QUESTIONS if requirements[key] is None or key in pending]
        return {
            **reset, "requirements": requirements, "missing": missing,
            "pending_clarifications": [key for key in QUESTIONS if key in pending],
            "status": "needs_input" if missing else "ready",
            "message": " ".join(QUESTIONS[key] for key in missing),
        }

    def autonomous_reads(state: CoachState, runtime: Runtime[Actor]):
        operation = state.get("operation", "plan")
        try:
            result = select_reads(runtime.context, {
                "operation": operation,
                "message": state.get("user_text"),
                "requirements": state.get("requirements", {}) if operation == "plan" else {},
                "report_fields": state.get("record_fields", {}) if operation == "record" else {},
            })
        except Exception as error:
            http_status = getattr(error, "status_code", None)
            return {
                "status": "tool_error", "user_text": None, "message": "目前無法完成資料查詢。",
                "generation_error": {"stage": "tool_loop", "type": type(error).__name__,
                                     "http_status": http_status if isinstance(http_status, int) else None},
            }
        trace = result["trace"]
        grouped = {"get_my_training_plan": {}, "get_my_training_history": {}, "search_dance_knowledge": {}}
        for entry in trace:
            if entry["status"] == "ok":
                key = "chunk_id" if entry["tool"] == "search_dance_knowledge" else "id"
                grouped[entry["tool"]].update({item[key]: item for item in entry["result"]})
        return {
            "status": result["status"], "tool_trace": trace, "generation_error": result.get("error"),
            "user_text": state.get("user_text") if operation == "record" and result["status"] == "ready" else None,
            "message": "工具查詢已達上限或無法完成。" if result["status"] != "ready" else "",
            "training_history": list(grouped["get_my_training_plan"].values()),
            "actual_history": list(grouped["get_my_training_history"].values()),
            "evidence": list(grouped["search_dance_knowledge"].values()),
        }

    def report(state: CoachState, runtime: Runtime[Actor]):
        return draft_report(state, runtime.context, report_extract, session_details)

    def collect(state: CoachState, runtime: Runtime[Actor]):
        actor = runtime.context
        requirements = state["requirements"]
        try:
            profile = tools.get_my_profile(actor)
            history = tools.get_my_training_history(actor)
            query = f'{requirements["dance_style"]}: {requirements["goal"]}'
            evidence = tools.search_dance_knowledge(query)
        except Exception:
            return {"status": "tool_error", "message": "目前無法讀取訓練資料或教材，請稍後再試。"}
        return {"profile": profile, "training_history": history, "evidence": evidence, "retrieval_query": query}

    def draft(state: CoachState):
        data = {key: state[key] for key in ("requirements", "profile", "training_history", "evidence")}
        if select_reads is not None:
            data["actual_history"] = state["actual_history"]
            data["request"] = state.get("turn_request")
        requirements = CoachRequirements.model_validate(data["requirements"])
        sources = {item["chunk_id"] for item in data["evidence"]}
        feedback = None
        for attempt in (1, 2):
            try:
                raw = generate(data, feedback)
            except Exception as error:
                http_status = getattr(error, "status_code", None)
                reason = getattr(error, "reason", None)
                return {
                    "generation_attempts": attempt, "generation_input": data,
                    "generation_error": {
                        "type": type(error).__name__,
                        "http_status": http_status if isinstance(http_status, int) else None,
                        "reason": reason if reason in ("max_output_tokens", "content_filter") else None,
                    },
                    "status": "generation_error",
                    "message": "目前無法產生草稿，請稍後再試。",
                }
            if isinstance(raw, dict) and set(raw) == {"clarification"}:
                question = raw["clarification"]
                if isinstance(question, str) and 0 < len(question.strip()) <= 500:
                    return {
                        "status": "needs_input", "message": question.strip(),
                        "generation_attempts": attempt, "generation_input": data,
                    }
            try:
                plan = CoachDraft.model_validate(raw)
                plan.check_requirements(requirements, sources)
            except ValueError:
                # Validation errors may contain raw provider output. Send only a fixed repair hint.
                feedback = (
                    "The draft failed validation. Verify all required fields, session count, "
                    "date range, activity minutes, unique IDs and evidence chunk IDs."
                )
                continue
            return {
                "plan_draft": plan.model_dump(mode="json"),
                "generation_attempts": attempt, "generation_input": data,
                "draft_version": state.get("draft_version", 0) + 1,
                "status": "draft_ready", "message": "草稿已產生，尚未儲存。",
            }
        return {"generation_attempts": attempt, "generation_input": data, "status": "invalid_draft", "message": "草稿未通過驗證，請調整需求後再試。"}

    def review_plan(state: CoachState):
        decision = interrupt({
            "draft_version": state["draft_version"],
            "draft": state.get("record_draft") or state.get("plan_draft"),
            "operation": state.get("operation", "plan"),
        })
        if decision["action"] == "modify":
            update = decision["update"]
            inputs = {"user_text": update} if isinstance(update, str) else {"update": update}
            return {
                **inputs, "operation": decision.get("operation", "plan"),
                "status": "revising", "plan_draft": None, "record_draft": None,
            }
        if decision["action"] == "cancel":
            return {
                "status": "cancelled", "plan_draft": None, "record_draft": None,
                "record_fields": {}, "record_pending": [], "message": "已取消草稿。",
            }
        return {"review_decision": decision, "status": "saving"}

    def save_plan(state: CoachState, runtime: Runtime[Actor]):
        try:
            plan_id = save(runtime.context, state)
        except PlanOverlap:
            return {
                "status": "plan_overlap", "plan_draft": None, "review_decision": None,
                "message": "日期與既有計畫重疊，請選擇另一個起始日。",
            }
        return {
            "status": "saved",
            ("saved_record_id" if state.get("operation") == "record" else "saved_plan_id"): plan_id,
            "plan_draft": None, "record_draft": None, "record_fields": {}, "record_pending": [],
            "review_decision": None,
            "message": "實際練習回報已儲存。" if state.get("operation") == "record" else "正式計畫已儲存。",
        }

    graph = StateGraph(CoachState, context_schema=Actor)
    graph.add_node("intake", intake)
    graph.add_node("tools", autonomous_reads if select_reads is not None else collect)
    graph.add_node("generate_plan", draft)
    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", lambda state: state["status"] == "ready", {True: "tools", False: END})
    def after_tools(state):
        if state["status"] != "ready":
            return "stop"
        return state.get("operation", "plan")

    paths = {"plan": "generate_plan", "stop": END}
    if report_extract is not None:
        graph.add_node("report", report)
        paths["record"] = "report"
        if save is None:
            graph.add_edge("report", END)
        else:
            graph.add_conditional_edges(
                "report", lambda state: state["status"] == "draft_ready",
                {True: "review_plan", False: END},
            )
    graph.add_conditional_edges("tools", after_tools, paths)
    if save is None:
        graph.add_edge("generate_plan", END)
    else:
        graph.add_node("review_plan", review_plan)
        graph.add_node("save_plan", save_plan)
        graph.add_conditional_edges(
            "generate_plan", lambda state: state["status"] == "draft_ready",
            {True: "review_plan", False: END},
        )
        graph.add_conditional_edges(
            "review_plan", lambda state: state["status"],
            {"revising": "intake", "saving": "save_plan", "cancelled": END},
        )
        graph.add_edge("save_plan", END)
    return graph.compile(checkpointer=checkpointer if checkpointer is not None else InMemorySaver())


def run_turn(graph, actor: Actor, thread_id: str, update: dict | str) -> CoachState:
    """Internal entry point. Scope checkpoints to the trusted backend actor."""
    config = {"configurable": {"thread_id": f"{actor.user_id}:{thread_id}"}}
    turn = {"user_text": update} if isinstance(update, str) else {"update": update}
    return graph.invoke(turn, config=config, context=actor)
