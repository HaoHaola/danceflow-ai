from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .actor import Actor
from .models import TrainingPlan, TrainingRecord, TrainingSession
from .schemas import TrainingRecordCreate, TrainingRecordResponse
from .training_plans import PlanStorageError, owned_session


class ActivityResultsMismatch(ValueError):
    pass


def validate_activity_results(item: TrainingSession, request: TrainingRecordCreate) -> None:
    expected = {activity["activity_id"] for activity in item.activities or []}
    actual = [result.activity_id for result in request.activity_results]
    if len(actual) != len(set(actual)) or set(actual) != expected:
        raise ActivityResultsMismatch("Provide one result per formal activity ID.")


def create_record(
    session: Session,
    actor: Actor,
    request: TrainingRecordCreate,
    *,
    before_commit: Callable[[Session, TrainingRecord], None] | None = None,
) -> TrainingRecordResponse:
    if session.in_transaction():
        raise PlanStorageError("Record creation requires a fresh database session.")
    try:
        item = owned_session(session, actor, request.session_id, lock=True)
        validate_activity_results(item, request)
        row = TrainingRecord(**request.model_dump(exclude={"activity_results"}), activity_results=[
            result.model_dump() for result in request.activity_results
        ])
        session.add(row)
        session.flush()
        if before_commit is not None:
            before_commit(session, row)
        result = TrainingRecordResponse.model_validate(row)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


def list_records(session: Session, actor: Actor, *, session_id: int | None = None) -> list[dict]:
    if session_id is not None:
        owned_session(session, actor, session_id)
    query = (
        select(TrainingRecord, TrainingSession.focus)
        .join(TrainingSession, TrainingSession.id == TrainingRecord.session_id)
        .join(TrainingPlan, TrainingPlan.id == TrainingSession.plan_id)
        .where(TrainingPlan.user_id == actor.user_id)
        .order_by(TrainingRecord.performed_on.desc(), TrainingRecord.id.desc())
        .limit(10)
    )
    if session_id is not None:
        query = query.where(TrainingRecord.session_id == session_id)
    return [
        {**TrainingRecordResponse.model_validate(row).model_dump(mode="json"), "planned_focus": focus}
        for row, focus in session.execute(query)
    ]
