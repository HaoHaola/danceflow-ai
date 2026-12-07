"""Run three Coach turns against a dedicated smoke database and the local RAG runtime."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from ..actor import Actor
from ..config import load_local_env
from ..db import create_db_engine
from ..models import User
from .adapters import build_runtime_coach
from .graph import run_turn


PARTIAL = {"dance_style": "Hip Hop", "goal": "讓 bounce 膝蓋和重心的動作更自然並維持穩定下拍"}
COMPLETE = {
    "level": "beginner", "start_date": "2026-12-09",
    "sessions_per_week": 2, "minutes_per_session": 20,
}
REVISION = {"minutes_per_session": 12}


def run_smoke(graph, actor: Actor) -> list[dict]:
    thread = uuid4().hex
    results = []
    for index, update in enumerate((PARTIAL, COMPLETE, REVISION), 1):
        if index > 1 and results[-1]["verification"] != "passed":
            results.append({"turn": index, "status": "not_run", "verification": "not_run"})
            continue
        started = perf_counter()
        state = run_turn(graph, actor, thread, update)
        elapsed = round((perf_counter() - started) * 1000, 1)
        draft = state.get("plan_draft")
        requirements = state.get("requirements", {})
        if index == 1:
            passed = (state["status"] == "needs_input" and not draft
                      and set(state["missing"]) == set(COMPLETE)
                      and state["generation_attempts"] == 0)
        else:
            expected = {**PARTIAL, **COMPLETE, **(REVISION if index == 3 else {})}
            passed = (
                state["status"] == "draft_ready"
                and state["draft_version"] == index - 1
                and requirements == expected
                and bool(draft)
                and all(item["duration_minutes"] <= expected["minutes_per_session"] for item in draft["sessions"])
            )
        results.append({
            "turn": index, "status": state["status"], "verification": "passed" if passed else "failed",
            "draft_version": state.get("draft_version", 0),
            "elapsed_ms": elapsed, "generation_attempts": state["generation_attempts"],
            "requirements": requirements, "missing": state["missing"],
            "sources": state["evidence"], "draft": draft,
            "generation_error": state.get("generation_error"),
        })
    return results



def run_text_smoke(graph, actor: Actor) -> list[dict]:
    thread = uuid4().hex
    results = []
    messages = (
        "我是 Hip Hop 初學者。",
        "我是 Hip Hop 初學者，目標是練習 Bounce。2026 年 12 月 9 日開始，七天練一次，每次 20 分鐘。",
        "每次時間改成 10 或 15 分鐘，我還沒決定。",
        "每次就改成 12 分鐘，其他需求照舊。",
        "目標改成練習 Running Man，其他需求照舊。",
    )
    for index, message in enumerate(messages, 1):
        if results and results[-1]["verification"] != "passed":
            results.append({"turn": index, "status": "not_run", "verification": "not_run"})
            continue
        started = perf_counter()
        state = run_turn(graph, actor, thread, message)
        elapsed = round((perf_counter() - started) * 1000, 1)
        requirements = state.get("requirements", {})
        draft = state.get("plan_draft")
        ready = state["status"] == "draft_ready" and bool(draft)
        if index == 1:
            passed = state["status"] == "needs_input" and set(state["missing"]) == {
                "goal", "start_date", "sessions_per_week", "minutes_per_session",
            }
        elif index == 2:
            passed = ready and (
                requirements["dance_style"].lower() == "hip hop"
                and requirements["level"] == "beginner"
                and "bounce" in requirements["goal"].lower()
                and requirements["start_date"] == "2026-12-09"
                and requirements["sessions_per_week"] == 1
                and requirements["minutes_per_session"] == 20
            )
        elif index == 3:
            passed = (
                state["status"] == "needs_input" and not draft
                and state["missing"] == ["minutes_per_session"]
                and requirements == results[1]["requirements"]
                and state["generation_attempts"] == 0
            )
        elif index == 4:
            passed = ready and requirements == {**results[1]["requirements"], **REVISION}
        else:
            prior = results[3]
            passed = ready and (
                requirements == {**prior["requirements"], "goal": requirements["goal"]}
                and "running man" in requirements["goal"].lower()
                and state["retrieval_query"] != prior["retrieval_query"]
                and bool(state["evidence"])
                and {item["chunk_id"] for item in state["evidence"]}
                != {item["chunk_id"] for item in prior["sources"]}
            )
        expected_version = (0, 1, 1, 2, 3)[index - 1]
        passed = passed and state.get("draft_version", 0) == expected_version
        results.append({
            "turn": index, "input": message, "status": state["status"],
            "verification": "passed" if passed else "failed",
            "elapsed_ms": elapsed, "draft_version": state.get("draft_version", 0),
            "generation_attempts": state["generation_attempts"], "requirements": requirements,
            "missing": state["missing"], "retrieval_query": state.get("retrieval_query"),
            "sources": state["evidence"], "draft": draft, "generation_error": state.get("generation_error"),
        })
    return results



def run_record_smoke(coach, sessions, actor: Actor) -> list[dict]:
    from ..schemas import TrainingPlanCreate
    from ..training_plans import create_plan, read_plan
    from ..training_records import list_records
    from .workflow import Confirmation

    def fixture_activities(session, plan):
        plan.sessions[0].activities = [{
            "activity_id": "bounce-drill", "name": "雙腳 Bounce", "minutes": 20,
            "instructions": ["慢數八拍屈膝下沉後回升"],
            "success_criteria": ["在數字拍下沉"], "source_chunk_ids": [],
        }]

    with sessions() as session:
        plan_id = create_plan(session, actor, TrainingPlanCreate(
            start_date="2026-12-09", title="Bounce 基礎", dance_style="Hip Hop",
            level="beginner", goals=["練習 Bounce"],
            sessions=[{"day_of_week": 3, "duration_minutes": 20, "focus": "雙腳 Bounce",
                       "instructions": "慢數八拍屈膝"}],
        ), before_commit=fixture_activities).id
    with sessions() as session:
        session_id = read_plan(session, actor, plan_id).sessions[0].id

    thread = coach.create_thread(actor)
    results = []

    def store(label, action, verify):
        started = perf_counter()
        value = action()
        passed = verify(value)
        results.append({
            "turn": len(results) + 1, "label": label, "status": value["status"],
            "verification": "passed" if passed else "failed",
            "elapsed_ms": round(1000 * (perf_counter() - started), 1),
            **{key: value.get(key) for key in (
                "missing", "session_candidates", "tool_trace", "record_draft",
                "draft_version", "saved_record_id", "generation_input", "plan_draft",
            )},
        })
        return passed

    def read_records():
        with sessions() as session:
            return list_records(session, actor, session_id=session_id)

    if not store("candidate lookup", lambda: coach.report(actor, thread, "我要回報之前安排的 Bounce 練習，不記得是哪一場。"), lambda v: (
        v["status"] == "needs_input" and "session_id" in v["missing"]
        and any(x["tool"] == "get_my_training_plan" and x["status"] == "ok" for x in v["tool_trace"])
        and any(x["session_id"] == session_id for x in v["session_candidates"])
    )):
        return results
    message = (
        f"我要回報 session {session_id}。2026 年 12 月 9 日，這一次實際只練了 8 分鐘。"
        "活動 bounce-drill 部分完成，難度 5 分。時間不夠，換重心太難，希望先練雙腳屈膝。"
    )
    if not store("draft report", lambda: coach.report(actor, thread, message), lambda v: (
        v["status"] == "draft_ready" and v["record_draft"]["actual_minutes"] == 8
        and v["record_draft"]["activity_results"] == [{"activity_id": "bounce-drill", "status": "partial"}]
        and not read_records()
    )):
        return results
    confirmation = Confirmation(
        expected_draft_version=results[-1]["draft_version"], idempotency_key="smoke-record"
    )
    if not store("confirm and retry", lambda: coach.confirm(actor, thread, confirmation), lambda v: (
        v["status"] == "saved" and coach.confirm(actor, thread, confirmation) == v
        and len(read_records()) == 1
    )):
        return results
    record_id = results[-1]["saved_record_id"]
    request = (
        "請先查上次的實際練習回報，再依時間不足、難度和未完成項目調整新計畫。"
        "我是 Hip Hop 初學者，目標是改善 Bounce。2026 年 12 月 16 日開始，"
        "七天練一次，每次最多 12 分鐘。"
    )
    store("adapt plan", lambda: coach.turn(actor, thread, request), lambda v: (
        v["status"] == "draft_ready"
        and any(x["tool"] == "get_my_training_history" and x["status"] == "ok" for x in v["tool_trace"])
        and any(row["id"] == record_id for row in v["generation_input"]["actual_history"])
        and v["plan_draft"]["sessions"][0]["duration_minutes"] <= 12
    ))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--text", action="store_true", help="Run the free-text acceptance turns.")
    modes.add_argument("--records", action="store_true", help="Run the Training Record and tool-call smoke.")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        result = {"overall": "not_run", "turns": [], "blocker": None}
        stage = "configuration"
        try:
            load_local_env()
            if not os.getenv("OPENAI_API_KEY", "").strip():
                raise ValueError("OpenAI key is missing.")
            if os.getenv("MYSQL_DATABASE") != "danceflow_week3_test":
                raise ValueError("Dedicated Week 3 test database is required.")
            if not args.artifact.is_dir():
                raise ValueError("The RAG artifact directory is unavailable.")

            stage = "runtime_import"
            from evaluations.rag.answer import RagService

            stage = "mysql_setup"
            engine = create_db_engine()
            try:
                sessions = sessionmaker(bind=engine)
                with sessions.begin() as session:
                    if session.scalar(text("SELECT DATABASE()")) != "danceflow_week3_test":
                        raise ValueError("Unexpected database.")
                    user = User(email=f"coach-smoke-{uuid4().hex}@example.com")
                    session.add(user)
                    session.flush()
                    actor = Actor(user.id)
                stage = "coach_run"
                rag = RagService(args.artifact, args.device)
                if args.records:
                    from .workflow import open_coach_workflow

                    with open_coach_workflow(engine, sessions, rag, args.output.with_suffix(".sqlite")) as coach:
                        result["turns"] = run_record_smoke(coach, sessions, actor)
                else:
                    graph = build_runtime_coach(sessions, rag)
                    run = run_text_smoke if args.text else run_smoke
                    result["turns"] = run(graph, actor)
                result["overall"] = "passed" if all(
                    turn["verification"] == "passed" for turn in result["turns"]
                ) else "failed"
            finally:
                engine.dispose()
        except Exception as error:
            result["blocker"] = {"stage": stage, "type": type(error).__name__}
            if stage == "configuration":
                result["blocker"]["detail"] = str(error)
            if stage == "coach_run":
                result["overall"] = "failed"
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
    for turn in result["turns"]:
        print(f"T{turn['turn']} {turn['status']} {turn['verification']}")
    print(f"{result['overall']} — {args.output}")
    return 0 if result["overall"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
