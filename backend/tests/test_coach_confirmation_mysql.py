from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import event, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.actor import Actor
from app.coach.graph import CoachTools, build_coach_graph
from app.coach.workflow import (
    CoachPlanWriter, CoachReviewConflict, CoachThreadNotFound, CoachWorkflow, Confirmation,
)
from app.models import CoachSaveReceipt, TrainingPlan, TrainingRecord, TrainingSession, User
from app.training_plans import ActivitiesLocked, PlanStorageError, SessionNotFound, owned_session, read_plan
from app.training_plans import replace_session_activities
from app.training_records import list_records


pytestmark = pytest.mark.mysql
REQUIREMENTS = {
    "goal": "Practice groove", "dance_style": "Hip Hop", "level": "beginner",
    "start_date": "2026-12-09", "sessions_per_week": 1, "minutes_per_session": 20,
}


def draft(data, feedback):
    return {
        "title": "Groove draft", "rationale": "Practice timing",
        "sessions": [{
            "scheduled_date": "2026-12-09", "focus": "Timing", "duration_minutes": 10,
            "activities": [{
                "activity_id": "groove-1", "name": "Groove", "minutes": 10,
                "instructions": ["Bend on the beat"],
                "success_criteria": ["Match eight counts"],
                "source_chunk_ids": ["groove-chunk"],
            }],
        }],
    }


@pytest.fixture
def runtime(mysql_engine, mysql_user_email, tmp_path):
    sessions = sessionmaker(bind=mysql_engine)
    actors = []
    with sessions.begin() as session:
        for _ in range(2):
            user = User(email=mysql_user_email())
            session.add(user)
            session.flush()
            actors.append(Actor(user.id))

    @contextmanager
    def open_workflow(fail_checkpoint=False, **options):
        writer = CoachPlanWriter(sessions)
        tools = CoachTools(lambda _: {}, lambda _: [], lambda _: [{"chunk_id": "groove-chunk"}])
        with SqliteSaver.from_conn_string(str(tmp_path / "checkpoint.sqlite")) as saver:
            if fail_checkpoint:
                put = saver.put

                def fail_on_saved_state(config, checkpoint, metadata, new_versions):
                    if checkpoint["channel_values"].get("status") == "saved":
                        raise OSError("Simulate failure writing the completed checkpoint.")
                    return put(config, checkpoint, metadata, new_versions)

                saver.put = fail_on_saved_state
            graph = build_coach_graph(tools, draft, checkpointer=saver, save=writer, **options)
            yield CoachWorkflow(mysql_engine, sessions, graph, writer)

    return open_workflow, actors, sessions


def confirm(version=1, key="retry-key"):
    return Confirmation(expected_draft_version=version, idempotency_key=key)


def test_restart_review_edit_cancel_and_ownership(runtime):
    open_workflow, (actor, stranger), _ = runtime
    with open_workflow() as coach:
        thread = coach.create_thread(actor)
        result = coach.turn(actor, thread, REQUIREMENTS)
        assert result["draft_version"] == 1
        assert result["__interrupt__"][0].value["draft_version"] == 1

    with open_workflow() as coach:
        assert coach.list_threads(actor) == [thread]
        assert coach.list_threads(stranger) == []
        for operation in (
            lambda: coach.state(stranger, thread),
            lambda: coach.turn(stranger, thread, REQUIREMENTS),
            lambda: coach.cancel(stranger, thread),
            lambda: coach.confirm(stranger, thread, confirm()),
        ):
            with pytest.raises(CoachThreadNotFound):
                operation()

        assert coach.state(actor, thread)["draft_version"] == 1
        assert coach.turn(actor, thread, {"minutes_per_session": None})["status"] == "needs_input"
        with pytest.raises(CoachReviewConflict):
            coach.confirm(actor, thread, confirm())
        assert coach.turn(actor, thread, {"minutes_per_session": 12})["draft_version"] == 2
        with pytest.raises(CoachReviewConflict):
            coach.confirm(actor, thread, confirm())
        assert coach.cancel(actor, thread)["status"] == "cancelled"
        with pytest.raises(CoachReviewConflict):
            coach.confirm(actor, thread, confirm(2))


def test_duplicate_confirmation_and_plan_details(runtime):
    open_workflow, (actor, _), sessions = runtime
    with open_workflow() as first, open_workflow() as second:
        thread = first.create_thread(actor)
        first.turn(actor, thread, REQUIREMENTS)
        barrier = Barrier(2)

        def save(coach):
            barrier.wait(timeout=5)
            return coach.confirm(actor, thread, confirm())

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(save, coach) for coach in (first, second)]
            results = [future.result(timeout=20) for future in futures]
        assert results[0] == results[1]
        assert results[0]["status"] == "saved"

    with sessions() as session:
        plans = list(session.scalars(select(TrainingPlan).where(TrainingPlan.user_id == actor.user_id)))
        assert len(plans) == 1
        exposed = read_plan(session, actor, plans[0].id).model_dump(mode="json")
        assert len(exposed["sessions"]) == 1
        assert exposed["sessions"][0]["scheduled_date"] == "2026-12-09"
        activity = exposed["sessions"][0]["activities"][0]
        assert activity["activity_id"] == "groove-1"
        assert activity["source_chunk_ids"] == ["groove-chunk"]


def test_concurrent_distinct_threads_commit_only_one_overlapping_plan(runtime):
    open_workflow, (actor, _), sessions = runtime
    with open_workflow() as first, open_workflow() as second:
        thread = first.create_thread(actor)
        other = second.create_thread(actor)
        first.turn(actor, thread, REQUIREMENTS)
        second.turn(actor, other, REQUIREMENTS)
        barrier = Barrier(2)

        def save(coach, thread_id):
            barrier.wait(timeout=5)
            return coach.confirm(actor, thread_id, confirm())

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(save, first, thread), executor.submit(save, second, other)]
            results = [future.result(timeout=20) for future in futures]
        assert {result["status"] for result in results} == {"saved", "plan_overlap"}

    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(TrainingPlan).where(
            TrainingPlan.user_id == actor.user_id
        )) == 1


def test_committed_receipt_recovers_after_save_node_failure(runtime):
    open_workflow, (actor, _), sessions = runtime
    with open_workflow(fail_checkpoint=True) as coach:
        thread = coach.create_thread(actor)
        coach.turn(actor, thread, REQUIREMENTS)
        with pytest.raises(OSError, match="completed checkpoint"):
            coach.confirm(actor, thread, confirm())
    with open_workflow() as coach:
        first = coach.confirm(actor, thread, confirm())
        assert first["status"] == "saved"
        assert coach.confirm(actor, thread, confirm()) == first
        assert coach.state(actor, thread)["status"] == "saved"
        with pytest.raises(CoachReviewConflict):
            coach.confirm(actor, thread, confirm(2))


def test_receipt_insert_failure_rolls_back_plan_and_sessions(runtime):
    open_workflow, (actor, _), sessions = runtime

    def break_receipt(mapper, connection, receipt):
        receipt.plan_id = None

    with open_workflow() as coach:
        thread = coach.create_thread(actor)
        coach.turn(actor, thread, REQUIREMENTS)
        event.listen(CoachSaveReceipt, "before_insert", break_receipt)
        try:
            with pytest.raises(PlanStorageError):
                coach.confirm(actor, thread, confirm())
        finally:
            event.remove(CoachSaveReceipt, "before_insert", break_receipt)
        with sessions() as session:
            assert session.get(CoachSaveReceipt, (thread, "retry-key")) is None
            assert session.scalar(select(TrainingPlan).where(TrainingPlan.user_id == actor.user_id)) is None
            assert session.scalar(select(func.count()).select_from(TrainingSession).join(TrainingPlan)
                                  .where(TrainingPlan.user_id == actor.user_id)) == 0
        assert coach.confirm(actor, thread, confirm())["status"] == "saved"


def test_same_thread_concurrent_edit_and_confirmation_agree(runtime):
    open_workflow, (actor, _), sessions = runtime
    with open_workflow() as first, open_workflow() as second:
        thread = first.create_thread(actor)
        first.turn(actor, thread, REQUIREMENTS)
        barrier = Barrier(2)

        def edit():
            barrier.wait(timeout=5)
            return first.turn(actor, thread, {"goal": "A different goal"})

        def save():
            barrier.wait(timeout=5)
            try:
                return second.confirm(actor, thread, confirm())
            except CoachReviewConflict:
                return {"status": "stale"}

        with ThreadPoolExecutor(max_workers=2) as executor:
            edited = executor.submit(edit)
            saved = executor.submit(save)
            assert edited.result(timeout=20)["draft_version"] == 2
            outcome = saved.result(timeout=20)

    with sessions() as session:
        plan = session.scalar(select(TrainingPlan).where(TrainingPlan.user_id == actor.user_id))
        if outcome["status"] == "saved":
            assert plan.goals == [REQUIREMENTS["goal"]]
        else:
            assert outcome["status"] == "stale"
            assert plan is None


def test_training_report_review_and_split_practice(runtime):
    open_workflow, (actor, stranger), sessions = runtime
    with open_workflow() as coach:
        plan_thread = coach.create_thread(actor)
        coach.turn(actor, plan_thread, REQUIREMENTS)
        plan_id = coach.confirm(actor, plan_thread, confirm())["saved_plan_id"]
        with sessions() as session:
            plan = read_plan(session, actor, plan_id).model_dump(mode="json")
        session_id = plan["sessions"][0]["id"]

    def choose_reads(_, state):
        return {"status": "ready", "trace": [{
            "tool": "get_my_training_plan", "status": "ok", "result": [plan],
        }]} if state["message"] == "That session" else {"status": "ready", "trace": []}

    def details(owner, item_id):
        with sessions() as session:
            item = owned_session(session, owner, item_id)
            return {"activities": item.activities}

    def extract(context):
        message = context["message"]
        update = {}
        if message.endswith("practice"):
            update = {
                "performed_on": "2026-12-09", "actual_minutes": 8,
                "activity_results": [{"activity_id": "groove-1", "status": "partial"}],
                "perceived_difficulty": 5, "feedback": "Ran out of time.",
            }
        elif message == "make it 6 minutes":
            update = {"actual_minutes": 6}
        return {"update": update, "ambiguous": []}

    with open_workflow(select_reads=choose_reads, report_extract=extract, session_details=details) as coach:
        thread = coach.create_thread(actor)
        first = coach.report(actor, thread, "That session")
        assert first["status"] == "needs_input"
        assert first["session_candidates"][0]["session_id"] == session_id
        assert coach.report(actor, thread, f"session {session_id} practice")["record_draft"]["actual_minutes"] == 8
        revised = coach.report(actor, thread, "make it 6 minutes")
        assert revised["record_draft"]["actual_minutes"] == 6
        assert revised["record_draft"]["activity_results"][0]["status"] == "partial"
        with sessions() as session:
            assert list_records(session, actor) == []
        with pytest.raises(CoachReviewConflict):
            coach.confirm(actor, thread, confirm())
        with pytest.raises(CoachThreadNotFound):
            coach.confirm(stranger, thread, confirm(2))
        result = coach.confirm(actor, thread, confirm(2))
        assert coach.confirm(actor, thread, confirm(2)) == result

        split = coach.report(actor, thread, f"session {session_id} practice")
        assert split["draft_version"] == 3
        second = coach.confirm(actor, thread, confirm(3, "second"))
        assert second["saved_record_id"] != result["saved_record_id"]

        discarded = coach.report(actor, thread, f"session {session_id} practice")
        assert coach.cancel(actor, thread)["status"] == "cancelled"
        with pytest.raises(CoachReviewConflict):
            coach.confirm(actor, thread, confirm(discarded["draft_version"], "cancelled"))

        stranger_thread = coach.create_thread(stranger)
        inaccessible = coach.report(stranger, stranger_thread, f"session {session_id} practice")
        assert inaccessible["status"] == "needs_input"
        assert "session_id" in inaccessible["missing"]

    with sessions() as session:
        records = list_records(session, actor, session_id=session_id)
        assert sorted(item["actual_minutes"] for item in records) == [6, 8]
        assert all(item["activity_results"][0]["status"] == "partial" for item in records)
    with sessions() as session:
        with pytest.raises(SessionNotFound):
            list_records(session, stranger, session_id=session_id)
    with sessions() as session:
        with pytest.raises(ActivitiesLocked):
            replace_session_activities(session, actor, session_id, [])


@pytest.fixture
def record_runtime(runtime):
    open_workflow, actors, sessions = runtime
    plan_ids = []
    session_ids = []
    with open_workflow() as coach:
        for actor in actors:
            thread = coach.create_thread(actor)
            coach.turn(actor, thread, REQUIREMENTS)
            plan_id = coach.confirm(actor, thread, confirm())["saved_plan_id"]
            plan_ids.append(plan_id)
            with sessions() as session:
                session_ids.append(read_plan(session, actor, plan_id).sessions[0].id)

    def details(actor, session_id):
        with sessions() as session:
            item = owned_session(session, actor, session_id)
            return {"activities": item.activities}

    def extract(context):
        if context["message"] == "這次練習 10 或 15 分鐘":
            return {"update": {}, "ambiguous": ["actual_minutes"]}
        return {"update": {
            "performed_on": "2026-12-09", "actual_minutes": 8,
            "activity_results": [{"activity_id": "groove-1", "status": "partial"}],
        }, "ambiguous": []}

    @contextmanager
    def open_records(**options):
        with open_workflow(
            select_reads=lambda *_: {"status": "ready", "trace": []},
            report_extract=extract, session_details=details, **options,
        ) as coach:
            yield coach

    return open_records, actors, sessions, plan_ids, session_ids


def test_record_clarification_invalidates_confirmable_draft(record_runtime):
    open_records, (actor, _), sessions, _, (session_id, _) = record_runtime
    with open_records() as coach:
        thread = coach.create_thread(actor)
        ready = coach.report(actor, thread, f"session {session_id} practice")
        assert ready["status"] == "draft_ready"
        pending = coach.report(actor, thread, "這次練習 10 或 15 分鐘")
        assert pending["status"] == "needs_input"
        assert pending["missing"] == ["actual_minutes"]
        assert pending["record_draft"] is None
        assert pending["record_fields"]["session_id"] == session_id
        with pytest.raises(CoachReviewConflict):
            coach.confirm(actor, thread, confirm(ready["draft_version"]))
    with sessions() as session:
        assert list_records(session, actor) == []
        assert session.get(CoachSaveReceipt, (thread, "retry-key")) is None


def test_record_history_is_owner_scoped_and_preserves_formal_activities(record_runtime):
    open_records, actors, sessions, plan_ids, session_ids = record_runtime
    with sessions() as session:
        before = [read_plan(session, actor, plan_id).sessions[0].activities
                  for actor, plan_id in zip(actors, plan_ids, strict=True)]
        assert all(before)
    saved = []
    with open_records() as coach:
        for actor, session_id in zip(actors, session_ids, strict=True):
            thread = coach.create_thread(actor)
            coach.report(actor, thread, f"session {session_id} practice")
            saved.append(coach.confirm(actor, thread, confirm())["saved_record_id"])
    for actor, plan_id, session_id, expected, record_id in zip(
        actors, plan_ids, session_ids, before, saved, strict=True
    ):
        with sessions() as session:
            rows = list_records(session, actor)
            assert [(row["id"], row["session_id"]) for row in rows] == [(record_id, session_id)]
            assert read_plan(session, actor, plan_id).sessions[0].activities == expected
        with sessions() as session:
            with pytest.raises(ActivitiesLocked):
                replace_session_activities(session, actor, session_id, [])


def test_record_receipt_insert_failure_rolls_back_and_can_retry(record_runtime):
    open_records, (actor, _), sessions, _, (session_id, _) = record_runtime

    def break_receipt(mapper, connection, receipt):
        receipt.record_id = None

    with open_records() as coach:
        thread = coach.create_thread(actor)
        coach.report(actor, thread, f"session {session_id} practice")
        event.listen(CoachSaveReceipt, "before_insert", break_receipt)
        try:
            with pytest.raises(DBAPIError, match="ck_coach_receipt_one_result"):
                coach.confirm(actor, thread, confirm())
        finally:
            event.remove(CoachSaveReceipt, "before_insert", break_receipt)
        with sessions() as session:
            assert list_records(session, actor) == []
            assert session.scalar(select(func.count()).select_from(CoachSaveReceipt).where(
                CoachSaveReceipt.thread_id == thread
            )) == 0
        assert coach.confirm(actor, thread, confirm())["status"] == "saved"


def test_record_receipt_recovers_after_checkpoint_failure(record_runtime):
    open_records, (actor, _), sessions, _, (session_id, _) = record_runtime
    with open_records(fail_checkpoint=True) as coach:
        thread = coach.create_thread(actor)
        coach.report(actor, thread, f"session {session_id} practice")
        with pytest.raises(OSError, match="completed checkpoint"):
            coach.confirm(actor, thread, confirm())
    with sessions() as session:
        receipt = session.get(CoachSaveReceipt, (thread, "retry-key"))
        committed_id = receipt.record_id
        assert committed_id is not None
    with open_records() as coach:
        expected = {"status": "saved", "saved_record_id": committed_id}
        assert coach.confirm(actor, thread, confirm()) == expected
        assert coach.confirm(actor, thread, confirm()) == expected
        assert coach.state(actor, thread)["saved_record_id"] == committed_id
    with sessions() as session:
        assert [row["id"] for row in list_records(session, actor)] == [committed_id]
        assert session.scalar(select(func.count()).select_from(CoachSaveReceipt).where(
            CoachSaveReceipt.thread_id == thread
        )) == 1
