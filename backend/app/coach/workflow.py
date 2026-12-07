"""Owner-scoped Coach operations for a shared MySQL and local SQLite runtime."""

from contextlib import contextmanager
from pathlib import Path
import re
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text

from ..actor import Actor
from ..models import CoachSaveReceipt, CoachThread, User
from ..schemas import TrainingPlanCreate, TrainingRecordCreate
from ..training_plans import UserNotFound, create_plan
from ..training_records import create_record
from .adapters import build_runtime_coach
from .schemas import CoachDraft, CoachRequirements


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_draft_version: int = Field(strict=True, gt=0)
    idempotency_key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")


class CoachThreadNotFound(Exception):
    pass


class CoachThreadBusy(Exception):
    pass


class CoachReviewConflict(Exception):
    pass


class CoachPlanWriter:
    def __init__(self, sessions):
        self.sessions = sessions

    def receipt(self, thread_id, confirmation: Confirmation) -> dict | None:
        with self.sessions() as session:
            receipt = session.get(CoachSaveReceipt, (thread_id, confirmation.idempotency_key))
            if receipt is not None:
                if receipt.draft_version != confirmation.expected_draft_version:
                    raise CoachReviewConflict("The key was already used for a different draft version.")
                if receipt.record_id is not None:
                    return {"status": "saved", "saved_record_id": receipt.record_id}
                return {"status": "saved", "saved_plan_id": receipt.plan_id}
            saved = session.scalar(
                select(CoachSaveReceipt).where(
                    CoachSaveReceipt.thread_id == thread_id,
                    CoachSaveReceipt.draft_version == confirmation.expected_draft_version,
                )
            )
            if saved is not None:
                raise CoachReviewConflict("That draft was saved with a different confirmation key.")
            return None

    def __call__(self, actor: Actor, state: dict) -> int:
        decision = state["review_decision"]
        thread_id = decision["thread_id"]
        confirmation = Confirmation.model_validate(decision["confirmation"])
        if confirmation.expected_draft_version != state["draft_version"]:
            raise CoachReviewConflict("The draft changed.")
        prior = self.receipt(thread_id, confirmation)
        if prior is not None:
            return prior.get("saved_record_id") or prior["saved_plan_id"]
        if state.get("operation") == "record":
            request = TrainingRecordCreate.model_validate(state["record_draft"])

            def attach_record_receipt(session, record):
                session.add(CoachSaveReceipt(
                    thread_id=thread_id, key=confirmation.idempotency_key,
                    draft_version=confirmation.expected_draft_version, record_id=record.id,
                ))

            with self.sessions() as session:
                return create_record(session, actor, request, before_commit=attach_record_receipt).id

        requirements = CoachRequirements.model_validate(state["requirements"])
        draft = CoachDraft.model_validate(state["plan_draft"])
        draft.check_requirements(requirements, {source["chunk_id"] for source in state["evidence"]})
        request = TrainingPlanCreate(
            title=draft.title,
            rationale=draft.rationale,
            start_date=requirements.start_date,
            dance_style=requirements.dance_style,
            level=requirements.level,
            goals=[requirements.goal],
            sessions=[
                {
                    "day_of_week": (item.scheduled_date or requirements.start_date).isoweekday(),
                    "duration_minutes": item.duration_minutes,
                    "focus": item.focus,
                    "instructions": " ".join(item.activities[0].instructions)[:1000],
                }
                for item in draft.sessions
            ],
        )

        def attach_receipt(session, plan):
            for row, item in zip(plan.sessions, draft.sessions, strict=True):
                row.scheduled_date = item.scheduled_date
                row.activities = [activity.model_dump(mode="json") for activity in item.activities]
            session.add(CoachSaveReceipt(
                thread_id=thread_id, key=confirmation.idempotency_key,
                draft_version=confirmation.expected_draft_version, plan_id=plan.id,
            ))

        with self.sessions() as session:
            return create_plan(session, actor, request, before_commit=attach_receipt).id


class CoachWorkflow:
    def __init__(self, engine, sessions, graph, writer: CoachPlanWriter):
        self.engine = engine
        self.sessions = sessions
        self.graph = graph
        self.writer = writer

    def create_thread(self, actor: Actor) -> str:
        thread_id = uuid4().hex
        with self.sessions.begin() as session:
            if session.get(User, actor.user_id) is None:
                raise UserNotFound
            session.add(CoachThread(id=thread_id, user_id=actor.user_id))
        return thread_id

    def list_threads(self, actor: Actor) -> list[str]:
        with self.sessions() as session:
            return list(session.scalars(
                select(CoachThread.id).where(CoachThread.user_id == actor.user_id)
                .order_by(CoachThread.created_at.desc(), CoachThread.id.desc())
            ))

    @contextmanager
    def _thread(self, actor: Actor, thread_id: str):
        if not re.fullmatch(r"[0-9a-f]{32}", thread_id):
            raise CoachThreadNotFound
        with self.sessions() as session:
            owner = session.scalar(select(CoachThread.user_id).where(CoachThread.id == thread_id))
            if owner != actor.user_id:
                raise CoachThreadNotFound
        # Use the canonical generated ID, not request casing or aliases, as the lock identity.
        with self.engine.connect() as connection:
            name = f"danceflow-coach:{thread_id}"
            if connection.scalar(text("SELECT GET_LOCK(:name, 5)"), {"name": name}) != 1:
                raise CoachThreadBusy
            try:
                yield {"configurable": {"thread_id": f"{actor.user_id}:{thread_id}"}}
            finally:
                try:
                    released = connection.scalar(text("SELECT RELEASE_LOCK(:name)"), {"name": name})
                    if released != 1:
                        connection.invalidate()
                except Exception:
                    connection.invalidate()

    def state(self, actor: Actor, thread_id: str) -> dict:
        with self._thread(actor, thread_id) as config:
            return self.graph.get_state(config).values

    def turn(self, actor: Actor, thread_id: str, update: str | dict) -> dict:
        return self._turn(actor, thread_id, update, "plan")

    def report(self, actor: Actor, thread_id: str, message: str) -> dict:
        if not isinstance(message, str) or not message.strip() or len(message) > 2000:
            raise ValueError("Provide 1 to 2000 characters of practice feedback.")
        return self._turn(actor, thread_id, message, "record")

    def _turn(self, actor: Actor, thread_id: str, update: str | dict, operation: str) -> dict:
        with self._thread(actor, thread_id) as config:
            snapshot = self.graph.get_state(config)
            if "save_plan" in snapshot.next:
                raise CoachReviewConflict("A confirmation is pending. Retry that confirmation.")
            if "review_plan" in snapshot.next:
                payload = Command(resume={"action": "modify", "update": update, "operation": operation})
            else:
                payload = {"user_text": update} if isinstance(update, str) else {"update": update}
                payload["operation"] = operation
            return self.graph.invoke(payload, config, context=actor, durability="sync")

    def cancel(self, actor: Actor, thread_id: str) -> dict:
        with self._thread(actor, thread_id) as config:
            snapshot = self.graph.get_state(config)
            if "review_plan" not in snapshot.next or not (snapshot.values.get("plan_draft") or snapshot.values.get("record_draft")):
                raise CoachReviewConflict("There is no draft awaiting review.")
            return self.graph.invoke(
                Command(resume={"action": "cancel"}), config, context=actor, durability="sync"
            )

    def confirm(self, actor: Actor, thread_id: str, confirmation: Confirmation) -> dict:
        with self._thread(actor, thread_id) as config:
            prior = self.writer.receipt(thread_id, confirmation)
            if prior is not None:
                try:
                    snapshot = self.graph.get_state(config)
                    decision = snapshot.values.get("review_decision") or {}
                    if snapshot.next == ("save_plan",) and decision.get("confirmation") == confirmation.model_dump():
                        self.graph.invoke(None, config, context=actor, durability="sync")
                except Exception:
                    # The durable business result is available even during checkpoint errors.
                    pass
                return prior
            snapshot = self.graph.get_state(config)
            state = snapshot.values
            if state.get("draft_version") != confirmation.expected_draft_version or not (state.get("plan_draft") or state.get("record_draft")):
                raise CoachReviewConflict("The requested draft is no longer confirmable.")
            if snapshot.next == ("save_plan",):
                if state["review_decision"]["confirmation"] != confirmation.model_dump():
                    raise CoachReviewConflict("Retry the confirmation with its original key.")
                payload = None
            elif snapshot.next == ("review_plan",) and state.get("status") == "draft_ready":
                payload = Command(resume={
                    "action": "confirm", "thread_id": thread_id,
                    "confirmation": confirmation.model_dump(),
                })
            else:
                raise CoachReviewConflict("The requested draft is no longer confirmable.")
            result = self.graph.invoke(payload, config, context=actor, durability="sync")
            key = "saved_record_id" if state.get("operation") == "record" else "saved_plan_id"
            return {"status": result["status"], key: result.get(key)}


@contextmanager
def open_coach_workflow(engine, sessions, rag_service, checkpoint_path: Path):
    """Keep the saver and its database connection open for the workflow lifetime."""
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    writer = CoachPlanWriter(sessions)
    with SqliteSaver.from_conn_string(str(checkpoint_path)) as saver:
        graph = build_runtime_coach(sessions, rag_service, checkpointer=saver, save=writer, autonomous=True)
        yield CoachWorkflow(engine, sessions, graph, writer)
