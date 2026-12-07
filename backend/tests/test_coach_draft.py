from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.actor import Actor
from app.coach.adapters import build_tools, generate_draft
from app.coach.graph import CoachTools, build_coach_graph, run_turn


REQUIREMENTS = {
    "goal": "練習 Hit", "dance_style": "Popping", "level": "beginner",
    "start_date": "2026-12-09", "sessions_per_week": 1, "minutes_per_session": 20,
}
ACTOR = Actor(7)


def plan(*, minutes=15, date="2026-12-15", source="chunk-1"):
    return {
        "title": "Hit 練習", "rationale": "先控制力度再跟拍",
        "sessions": [{
            "scheduled_date": date, "focus": "下拍控制", "duration_minutes": minutes,
            "activities": [{
                "activity_id": "hit-1", "name": "下拍 Hit", "minutes": minutes,
                "instructions": ["慢速跟拍"], "success_criteria": ["連續四次對拍"],
                "source_chunk_ids": [source] if source else [],
            }],
        }],
    }


@pytest.fixture
def setup():
    tools = CoachTools(Mock(return_value={}), Mock(return_value=[]),
                       Mock(return_value=[{"chunk_id": "chunk-1", "text": "Hit evidence"}]))
    generator = Mock(return_value=plan())
    return build_coach_graph(tools, generator), tools, generator


def test_two_turns_and_draft_revision(setup):
    graph, tools, generator = setup
    result = run_turn(graph, ACTOR, "a", {"goal": "練習 Hit"})
    assert result["status"] == "needs_input"
    assert "goal" not in result["missing"]
    assert result["generation_attempts"] == 0
    tools.get_my_profile.assert_not_called()
    generator.assert_not_called()
    result = run_turn(graph, ACTOR, "a", {k: v for k, v in REQUIREMENTS.items() if k != "goal"})
    assert result["status"] == "draft_ready"
    assert result["draft_version"] == 1
    assert result["generation_attempts"] == 1
    assert result["training_history"] == []
    result = run_turn(graph, ACTOR, "a", {"minutes_per_session": 15})
    assert result["draft_version"] == 2
    assert result["requirements"]["goal"] == REQUIREMENTS["goal"]
    result = run_turn(graph, ACTOR, "a", {"start_date": None})
    assert result["plan_draft"] is None
    assert result["missing"] == ["start_date"]


def test_history_and_actor_isolation(setup):
    graph, tools, generator = setup
    tools.get_my_training_history.return_value = [{"id": 23, "goals": ["跟拍"]}]
    run_turn(graph, ACTOR, "a", REQUIREMENTS)
    assert generator.call_args.args[0]["training_history"][0]["id"] == 23
    tools.get_my_training_history.assert_called_once_with(ACTOR)
    other = run_turn(graph, Actor(8), "a", {})
    assert other["status"] == "needs_input"
    assert other["plan_draft"] is None


@pytest.mark.parametrize("invalid", [
    plan(minutes=21), plan(date="2026-12-16"), plan(source="invented"),
    {**plan(), "sessions": []},
])
def test_invalid_plans_are_bounded(setup, invalid):
    graph, _, generator = setup
    generator.return_value = invalid
    result = run_turn(graph, ACTOR, "a", REQUIREMENTS)
    assert result["status"] == "invalid_draft"
    assert result["generation_attempts"] == 2
    assert result["plan_draft"] is None
    assert generator.call_count == 2
    assert generator.call_args.args[1]


def test_repair_can_succeed_without_sources(setup):
    graph, tools, generator = setup
    tools.search_dance_knowledge.return_value = []
    generator.side_effect = [plan(), plan(source=None)]
    assert run_turn(graph, ACTOR, "a", REQUIREMENTS)["status"] == "draft_ready"
    assert generator.call_count == 2


def test_tool_failure_does_not_call_generator(setup):
    graph, tools, generator = setup
    tools.search_dance_knowledge.side_effect = RuntimeError("private details")
    result = run_turn(graph, ACTOR, "a", REQUIREMENTS)
    assert result["status"] == "tool_error"
    assert "private details" not in result["message"]
    generator.assert_not_called()


def test_provider_failure_clears_old_draft(setup):
    graph, _, generator = setup
    assert run_turn(graph, ACTOR, "a", REQUIREMENTS)["plan_draft"]
    generator.side_effect = RuntimeError("private details")
    result = run_turn(graph, ACTOR, "a", {"minutes_per_session": 15})
    assert result["status"] == "generation_error"
    assert result["plan_draft"] is None
    assert generator.call_count == 2


def test_adapter_uses_shared_plan_service_and_retrieved_sources(monkeypatch):
    from contextlib import nullcontext
    db = Mock()
    saved = Mock()
    saved.model_dump.return_value = {"id": 3}
    list_plans = Mock(return_value=[saved])
    monkeypatch.setattr("app.coach.adapters.list_plans", list_plans)
    retrieve = Mock(return_value={"sources": {"S1": {"chunk_id": "chunk-1"}}})
    tools = build_tools(lambda: nullcontext(db), retrieve)
    assert tools.get_my_profile(ACTOR) == {}
    assert tools.get_my_training_history(ACTOR) == [{"id": 3}]
    list_plans.assert_called_once_with(db, ACTOR, 7, limit=5, offset=0)
    assert tools.search_dance_knowledge("Hit") == [{"chunk_id": "chunk-1"}]


def test_openai_adapter_requests_json_without_external_call():
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(status="completed", output_text='{"title":"Hit"}')
    assert generate_draft(client, "fake-model", {"requirements": REQUIREMENTS}, None) == {"title": "Hit"}
    assert "JSON object" in client.responses.create.call_args.kwargs["instructions"]


def test_wrong_activity_total_cannot_be_used(setup):
    graph, _, generator = setup
    invalid = plan()
    invalid["sessions"][0]["activities"][0]["minutes"] = 10
    generator.return_value = invalid
    result = run_turn(graph, ACTOR, "a", REQUIREMENTS)
    assert result["status"] == "invalid_draft"
    assert generator.call_count == 2


def test_invalid_update_never_calls_tools_and_previous_requirements_can_be_reused(setup):
    graph, tools, generator = setup
    run_turn(graph, ACTOR, "a", {"goal": "練習 Hit"})
    result = run_turn(graph, ACTOR, "a", {"sessions_per_week": 0})
    assert result["status"] == "invalid_input"
    assert result["requirements"]["goal"] == "練習 Hit"
    generator.assert_not_called()
    tools.get_my_profile.assert_not_called()


def test_smoke_reuses_graph_and_records_all_turns(setup):
    from app.coach.smoke import run_smoke

    graph, _, generator = setup

    def generate(data, _):
        minutes = data["requirements"]["minutes_per_session"]
        draft = plan(minutes=minutes)
        draft["sessions"].append({**draft["sessions"][0], "scheduled_date": "2026-12-12"})
        return draft

    generator.side_effect = generate
    turns = run_smoke(graph, ACTOR)
    assert [turn["verification"] for turn in turns] == ["passed"] * 3
    assert [turn["draft_version"] for turn in turns] == [0, 1, 2]
    assert [turn["generation_attempts"] for turn in turns] == [0, 1, 1]


def test_freetext_turns_keep_fields_and_refresh_evidence(setup):
    _, tools, generator = setup
    extract = Mock(side_effect=[
        {"update": {"dance_style": "Popping"}, "ambiguous": []},
        {"update": REQUIREMENTS, "ambiguous": []},
        {"update": {}, "ambiguous": ["minutes_per_session"]},
        {"update": {"goal": "改練 waves"}, "ambiguous": []},
        {"update": {"minutes_per_session": 15}, "ambiguous": []},
    ])
    tools.search_dance_knowledge.side_effect = [
        [{"chunk_id": "chunk-1"}], [{"chunk_id": "wave"}],
    ]
    generator.side_effect = [plan(), plan(source="wave")]
    graph = build_coach_graph(tools, generator, extract)
    first = run_turn(graph, ACTOR, "text", "想練 Popping")
    assert first["status"] == "needs_input"
    assert "level" in first["missing"]
    ready = run_turn(graph, ACTOR, "text", "完整安排")
    assert ready["status"] == "draft_ready"
    for message in ("改成 10 或 15 分鐘", "目標改練 waves"):
        ambiguous = run_turn(graph, ACTOR, "text", message)
        assert ambiguous["status"] == "needs_input"
        assert ambiguous["missing"] == ["minutes_per_session"]
        assert ambiguous["plan_draft"] is None
        assert ambiguous["requirements"]["minutes_per_session"] == 20
    assert tools.search_dance_knowledge.call_count == 1
    revised = run_turn(graph, ACTOR, "text", "決定每次 15 分鐘")
    assert revised["requirements"] == {**ready["requirements"], "goal": "改練 waves", "minutes_per_session": 15}
    assert revised["draft_version"] == 2
    assert revised["retrieval_query"] == "Popping: 改練 waves"
    assert generator.call_args.args[0]["evidence"] == [{"chunk_id": "wave"}]


@pytest.mark.parametrize("extraction", [
    {"update": {"user_id": 8}, "ambiguous": []},
    {"update": {"minutes_per_session": 20}, "ambiguous": ["minutes_per_session"]},
    {"update": {"start_date": None}, "ambiguous": []},
])
def test_invalid_freetext_extraction_does_not_reach_tools(setup, extraction):
    _, tools, generator = setup
    graph = build_coach_graph(tools, generator, Mock(return_value=extraction))
    assert run_turn(graph, ACTOR, "text", "更新安排")["status"] == "extraction_error"
    tools.search_dance_knowledge.assert_not_called()
    generator.assert_not_called()


def test_complete_freetext_input_from_new_thread_reaches_draft(setup):
    _, tools, generator = setup
    extract = Mock(return_value={"update": REQUIREMENTS, "ambiguous": []})
    graph = build_coach_graph(tools, generator, extract)
    message = "我是 Popping 初學者，想練習 Hit，2026-12-09 開始，一週練一次，每次 20 分鐘。"
    result = run_turn(graph, ACTOR, "new", message)
    assert result["status"] == "draft_ready"
    assert result["requirements"] == REQUIREMENTS
    extract.assert_called_once_with(message, {})
    tools.search_dance_knowledge.assert_called_once_with("Popping: 練習 Hit")


def test_model_selected_actual_history_reaches_next_plan_generation(setup):
    _, tools, generator = setup
    actual = {"id": 12, "actual_minutes": 8, "feedback": "Ran out of time"}
    select_reads = Mock(return_value={"status": "ready", "trace": [{
        "tool": "get_my_training_history", "status": "ok", "result": [actual],
    }]})
    graph = build_coach_graph(tools, generator, select_reads=select_reads)
    generator.return_value = plan(source=None)
    result = run_turn(graph, ACTOR, "actual-history", REQUIREMENTS)
    assert result["status"] == "draft_ready"
    assert result["generation_input"]["actual_history"] == [actual]
    assert result["generation_input"]["training_history"] == []
    assert generator.call_args.args[0]["actual_history"] == [actual]
    tools.get_my_training_history.assert_not_called()
    tools.search_dance_knowledge.assert_not_called()
