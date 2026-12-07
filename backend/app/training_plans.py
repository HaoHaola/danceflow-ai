from collections.abc import Callable
from datetime import UTC, date, timedelta

from pydantic import ValidationError
from pymysql.err import IntegrityError as MySQLIntegrityError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from .actor import Actor
from .models import TrainingPlan, TrainingSession, User
from .schemas import TrainingPlanCreate, TrainingPlanResponse, TrainingSessionResponse


class PlanNotFound(Exception):
    pass


class UserNotFound(Exception):
    pass


class PlanOverlap(Exception):
    pass


class PlanStorageError(Exception):
    pass


def plan_response(plan: TrainingPlan) -> TrainingPlanResponse:
    return TrainingPlanResponse(
        id=plan.id,
        user_id=plan.user_id,
        title=plan.title,
        dance_style=plan.dance_style,
        level=plan.level,
        goals=plan.goals,
        start_date=plan.start_date,
        rationale=plan.rationale,
        status=plan.status,
        created_at=plan.created_at.replace(tzinfo=UTC),
        sessions=[
            TrainingSessionResponse.model_validate(item, from_attributes=True)
            for item in plan.sessions
        ],
    )


def create_plan(
    session: Session,
    actor: Actor,
    request: TrainingPlanCreate,
    *,
    before_commit: Callable[[Session, TrainingPlan], None] | None = None,
) -> TrainingPlanResponse:
    """Lock the owner row before checking ranges and commit the plan with its sessions."""
    if request.user_id is not None and request.user_id != actor.user_id:
        raise UserNotFound

    # MySQL's consistent snapshot must be created after the owner lock is held.
    if session.in_transaction():
        raise PlanStorageError("Plan creation requires a fresh database session.")

    plan = TrainingPlan(
        user_id=actor.user_id,
        status="active",
        **request.model_dump(exclude={"user_id", "sessions"}),
        sessions=[
            TrainingSession(position=position, **item.model_dump())
            for position, item in enumerate(request.sessions)
        ],
    )
    try:
        owner = session.scalar(select(User.id).where(User.id == actor.user_id).with_for_update())
        if owner is None:
            raise UserNotFound

        # Two inclusive seven-day ranges intersect when their starts differ by at most six days.
        span = timedelta(days=6)
        earliest = max(date(1000, 1, 1), request.start_date - span)
        latest = request.start_date + span
        overlap = session.scalar(
            select(TrainingPlan.id)
            .where(
                TrainingPlan.user_id == actor.user_id,
                TrainingPlan.status != "cancelled",
                TrainingPlan.start_date.between(earliest, latest),
            )
            .limit(1)
        )
        if overlap is not None:
            raise PlanOverlap

        session.add(plan)
        session.flush()
        session.refresh(plan, attribute_names=["created_at"])
        if before_commit is not None:
            before_commit(session, plan)
        response = plan_response(plan)
        session.commit()
        return response
    except (UserNotFound, PlanOverlap):
        session.rollback()
        raise
    except IntegrityError as error:
        session.rollback()
        original = error.orig
        if (
            isinstance(original, MySQLIntegrityError)
            and len(original.args) == 2
            and original.args[0] == 1452
            and isinstance(original.args[1], str)
            and "CONSTRAINT `fk_training_plans_user` FOREIGN KEY" in original.args[1]
        ):
            raise UserNotFound from None
        raise PlanStorageError("Database operation failed.") from None
    except SQLAlchemyError:
        session.rollback()
        raise PlanStorageError("Database operation failed.") from None
    except ValidationError:
        session.rollback()
        raise PlanStorageError("Invalid training plan response.") from None


def read_plan(session: Session, actor: Actor, plan_id: int) -> TrainingPlanResponse:
    try:
        plan = session.scalar(
            select(TrainingPlan)
            .where(TrainingPlan.id == plan_id, TrainingPlan.user_id == actor.user_id)
            .options(selectinload(TrainingPlan.sessions))
        )
        if plan is None:
            raise PlanNotFound
        return plan_response(plan)
    except SQLAlchemyError:
        raise PlanStorageError("Database operation failed.") from None
    except ValidationError:
        raise PlanStorageError("Invalid training plan response.") from None


def list_plans(
    session: Session, actor: Actor, user_id: int, limit: int, offset: int
) -> list[TrainingPlanResponse]:
    if user_id != actor.user_id:
        raise UserNotFound
    try:
        if session.get(User, actor.user_id) is None:
            raise UserNotFound
        query = (
            select(TrainingPlan)
            .where(TrainingPlan.user_id == actor.user_id)
            .order_by(TrainingPlan.id.desc())
            .limit(limit)
            .offset(offset)
            .options(selectinload(TrainingPlan.sessions))
        )
        return [plan_response(plan) for plan in session.scalars(query)]
    except SQLAlchemyError:
        raise PlanStorageError("Database operation failed.") from None
    except ValidationError:
        raise PlanStorageError("Invalid training plan response.") from None


class SessionNotFound(Exception):
    pass


class ActivitiesLocked(Exception):
    pass


def owned_session(session: Session, actor: Actor, session_id: int, *, lock: bool = False) -> TrainingSession:
    query = (
        select(TrainingSession)
        .join(TrainingPlan)
        .where(TrainingSession.id == session_id, TrainingPlan.user_id == actor.user_id)
    )
    item = session.scalar(query.with_for_update() if lock else query)
    if item is None:
        raise SessionNotFound
    return item


def replace_session_activities(session: Session, actor: Actor, session_id: int, activities: list[dict]) -> None:
    """Preserve activity IDs throughout a plan after any session has been reported."""
    from .models import TrainingRecord

    if session.in_transaction():
        raise PlanStorageError("Activity changes require a fresh database session.")
    with session.begin():
        item = owned_session(session, actor, session_id, lock=True)
        # The joined locking read holds the parent plan row. Record creation acquires
        # the same lock for any of its sessions before validating and inserting.
        record = session.scalar(
            select(TrainingRecord.id)
            .join(TrainingSession)
            .where(TrainingSession.plan_id == item.plan_id)
            .limit(1)
        )
        if record is not None:
            raise ActivitiesLocked
        item.activities = activities
