from unittest.mock import MagicMock, Mock

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from app.actor import Actor
from app.coach.tool_loop import MAX_MODEL_CALLS, MAX_TOOL_CALLS, run_read_loop


def call(name, args, index=1):
    return {"name": name, "args": args, "id": f"call-{index}"}


def test_no_tools_are_executed_if_model_finishes():
    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(content="done")
    sessions, retrieve = Mock(), Mock()
    result = run_read_loop(model, sessions, retrieve, Actor(7), {"message": "hello"})
    assert result == {"status": "ready", "trace": []}
    sessions.assert_not_called()
    retrieve.assert_not_called()


def test_model_controls_read_order_and_receives_tool_message(monkeypatch):
    audit = []
    model = Mock()
    bound = model.bind_tools.return_value
    replies = iter([
        AIMessage(content="", tool_calls=[call("get_my_training_history", {"session_id": 10})]),
        AIMessage(content="", tool_calls=[call("search_dance_knowledge", {"query": "groove"}, 2)]),
        AIMessage(content="done"),
    ])

    def invoke(messages):
        audit.append(list(messages))
        return next(replies)

    bound.invoke.side_effect = invoke
    history = Mock(return_value=[{"id": 1, "actual_minutes": 8}])
    monkeypatch.setattr("app.coach.tool_loop.list_records", history)
    sessions = MagicMock()
    retrieve = Mock(return_value={"sources": {"S1": {"chunk_id": "groove"}}})
    actor = Actor(7)
    result = run_read_loop(model, sessions, retrieve, actor, {"message": "Use last practice"})
    assert [item["tool"] for item in result["trace"]] == ["get_my_training_history", "search_dance_knowledge"]
    assert isinstance(audit[1][-1], ToolMessage)
    assert audit[1][-1].tool_call_id == "call-1"
    assert "actual_minutes" in audit[1][-1].content
    assert "groove" in audit[2][-1].content
    assert history.call_args.args[1] == actor


@pytest.mark.parametrize("count", [1, MAX_TOOL_CALLS + 1])
def test_loop_limits_stop_execution(count):
    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="", tool_calls=[call("search_dance_knowledge", {"query": "groove"}, i) for i in range(count)]
    )
    retrieve = Mock(return_value={"sources": {}})
    result = run_read_loop(model, Mock(), retrieve, Actor(7), {})
    assert result["status"] == "tool_limit"
    assert retrieve.call_count == (MAX_MODEL_CALLS if count == 1 else 0)


def test_model_cannot_provide_owner_id():
    model = Mock()
    model.bind_tools.return_value.invoke.side_effect = [
        AIMessage(content="", tool_calls=[call("get_my_training_plan", {"user_id": 99})]),
        AIMessage(content="done"),
    ]
    sessions = MagicMock()
    result = run_read_loop(model, sessions, Mock(), Actor(7), {})
    assert result["trace"][0]["status"] == "error"
    sessions.assert_not_called()


def test_report_combines_explicit_activity_results_across_turns():
    from app.coach.report import draft_report

    actor = Actor(7)
    details = Mock(return_value={"activities": [{"activity_id": "first"}, {"activity_id": "second"}]})
    extract = Mock(side_effect=[
        {"update": {"performed_on": "2026-12-09", "actual_minutes": 8,
                    "activity_results": [{"activity_id": "first", "status": "partial"}]}, "ambiguous": []},
        {"update": {"activity_results": [{"activity_id": "second", "status": "not_attempted"}]}, "ambiguous": []},
    ])
    first = draft_report({"user_text": "session 20 first partial", "training_history": []}, actor, extract, details)
    assert first["missing"] == ["activity_results"]
    second = draft_report({**first, "user_text": "second not attempted", "training_history": []}, actor, extract, details)
    assert second["status"] == "draft_ready"
    assert second["record_draft"]["activity_results"] == [
        {"activity_id": "first", "status": "partial"},
        {"activity_id": "second", "status": "not_attempted"},
    ]


def test_cumulative_tool_limit_does_not_execute_second_batch():
    model = Mock()
    invoke = model.bind_tools.return_value.invoke
    invoke.side_effect = [
        AIMessage(content="", tool_calls=[
            call("search_dance_knowledge", {"query": "groove"}, i)
            for i in range(MAX_TOOL_CALLS - 1)
        ]),
        AIMessage(content="", tool_calls=[
            call("search_dance_knowledge", {"query": "bounce"}, MAX_TOOL_CALLS + i)
            for i in range(2)
        ]),
    ]
    retrieve = Mock(return_value={"sources": {}})
    result = run_read_loop(model, Mock(), retrieve, Actor(7), {})
    assert result["status"] == "tool_limit"
    assert len(result["trace"]) == retrieve.call_count == MAX_TOOL_CALLS - 1
    assert invoke.call_count == 2


@pytest.mark.parametrize(("name", "args"), [
    ("unknown_tool", {}), ("search_dance_knowledge", {"query": ["groove"]}),
])
def test_invalid_tool_request_returns_error_message_with_original_call_id(name, args):
    model = Mock()
    retrieve = Mock()

    def respond(messages):
        if not isinstance(messages[-1], ToolMessage):
            return AIMessage(content="", tool_calls=[call(name, args, 7)])
        error = messages[-1]
        assert error.status == "error"
        assert error.tool_call_id == "call-7"
        assert "unavailable" in error.content
        return AIMessage(content="done")

    model.bind_tools.return_value.invoke.side_effect = respond
    result = run_read_loop(model, Mock(), retrieve, Actor(7), {})
    assert result["status"] == "ready"
    assert result["trace"][0]["status"] == "error"
    retrieve.assert_not_called()


@pytest.mark.parametrize(("name", "service"), [
    ("get_my_training_plan", "list_plans"),
    ("get_my_training_history", "list_records"),
])
def test_optional_tool_empty_arguments_are_repaired(monkeypatch, name, service):
    reader = Mock(return_value=[])
    monkeypatch.setattr(f"app.coach.tool_loop.{service}", reader)
    model = Mock()

    def respond(messages):
        if not isinstance(messages[-1], ToolMessage):
            return AIMessage(content="", invalid_tool_calls=[{"name": name, "args": "", "id": "call-empty"}])
        assert messages[-1].tool_call_id == "call-empty"
        assert messages[-1].status == "success"
        assert messages[-2].tool_calls[0]["args"] == {}
        return AIMessage(content="done")

    model.bind_tools.return_value.invoke.side_effect = respond
    result = run_read_loop(model, MagicMock(), Mock(), Actor(7), {})
    assert result == {"status": "ready", "trace": [
        {"tool": name, "arguments": {}, "status": "ok", "result": []},
    ]}
    reader.assert_called_once()


def test_unrepairable_tool_call_stops_without_execution():
    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(content="", invalid_tool_calls=[
        {"name": "get_my_training_plan", "args": "{", "id": "bad"},
    ])
    sessions = Mock()
    result = run_read_loop(model, sessions, Mock(), Actor(7), {})
    assert result == {"status": "tool_error", "trace": [], "error": {"type": "InvalidToolCall"}}
    sessions.assert_not_called()


@pytest.mark.parametrize("operation", ["plan", "record"])
def test_unexpected_autonomous_tool_exception_stops_graph(operation):
    from app.coach.graph import CoachTools, build_coach_graph

    model = Mock()
    model.bind_tools.return_value.invoke.return_value = AIMessage(
        content="", tool_calls=[call("search_dance_knowledge", {"query": "groove"})],
    )
    retrieve = Mock(side_effect=RuntimeError("private tool details"))
    generate = Mock()
    extract_report = Mock()
    actor = Actor(7)
    graph = build_coach_graph(
        CoachTools(Mock(), Mock(), Mock()), generate, report_extract=extract_report,
        select_reads=lambda owner, state: run_read_loop(model, Mock(), retrieve, owner, state),
    )
    result = graph.invoke({
        "operation": operation, "user_text": "report" if operation == "record" else None,
        "update": {"goal": "groove", "dance_style": "Hip Hop", "level": "beginner",
                   "start_date": "2026-12-09", "sessions_per_week": 1, "minutes_per_session": 10},
    }, {"configurable": {"thread_id": "test"}}, context=actor)
    assert result["status"] == "tool_error"
    assert result["generation_error"]["type"] == "RuntimeError"
    assert "private tool details" not in str(result)
    assert result["record_draft"] is result["plan_draft"] is None
    generate.assert_not_called()
    extract_report.assert_not_called()


@pytest.mark.parametrize("prior_complete", [False, True])
@pytest.mark.parametrize(("field", "message"), [
    ("actual_minutes", "這次練習 10 或 15 分鐘"),
    ("performed_on", "日期改成 12 月 9 日，年份不確定"),
])
def test_report_ambiguous_value_requires_clarification(field, message, prior_complete):
    from app.coach.report import draft_report

    fields = {
        "session_id": 20, "actual_minutes": 8, "performed_on": "2026-12-09", "activity_results": [],
    }
    expected = fields.copy()
    if not prior_complete:
        del expected[field]
    details = Mock(return_value={"activities": []})
    extract = Mock(return_value={"update": {}, "ambiguous": [field]})
    result = draft_report({
        "user_text": message, "training_history": [], "record_fields": expected,
        "record_draft": fields if prior_complete else None,
    }, Actor(7), extract, details)
    assert result["status"] == "needs_input"
    assert result["missing"] == [field]
    assert result["record_draft"] is None
    assert result["record_fields"] == expected
    details.assert_called_once_with(Actor(7), 20)


@pytest.mark.parametrize("message", ["session 20 或 session 21", "session 999"])
def test_report_rejects_multiple_or_missing_session_ids(message):
    from app.coach.report import draft_report
    from app.training_plans import SessionNotFound

    details = Mock(side_effect=SessionNotFound)
    result = draft_report({
        "user_text": message, "training_history": [],
    }, Actor(7), Mock(return_value={"update": {"session_id": 20}, "ambiguous": []}), details)
    assert result["status"] == "needs_input"
    assert "session_id" in result["missing"]
    assert "session_id" not in result["record_fields"]
    assert result["record_draft"] is None
    if message == "session 999":
        details.assert_called_once_with(Actor(7), 999)
    else:
        details.assert_not_called()


@pytest.mark.parametrize("ids", [("unknown",), ("first", "first")])
def test_report_rejects_unknown_or_duplicate_activities(ids):
    from app.coach.report import draft_report

    extract = Mock(return_value={"update": {
        "performed_on": "2026-12-09", "actual_minutes": 8,
        "activity_results": [{"activity_id": item, "status": "partial"} for item in ids],
    }, "ambiguous": []})
    result = draft_report({"user_text": "session 20", "training_history": []}, Actor(7), extract,
                          Mock(return_value={"activities": [{"activity_id": "first"}]}))
    assert result["status"] == "needs_input"
    assert result["missing"] == ["activity_results"]
    assert "activity_results" not in result["record_fields"]
    assert result["record_draft"] is None


def test_switching_session_clears_activity_results_even_with_same_activity_id():
    from app.coach.report import draft_report

    prior = {
        "session_id": 20, "performed_on": "2026-12-09", "actual_minutes": 8,
        "activity_results": [{"activity_id": "shared", "status": "partial"}],
    }
    extract = Mock(return_value={"update": {}, "ambiguous": []})
    result = draft_report({
        "user_text": "改成 session 21", "training_history": [], "record_fields": prior,
    }, Actor(7), extract, Mock(return_value={"activities": [{"activity_id": "shared"}]}))
    assert result["record_fields"]["session_id"] == 21
    assert "activity_results" not in extract.call_args.args[0]["prior_report"]
    assert result["missing"] == ["activity_results"]
    assert result["record_draft"] is None


def test_recoverable_service_error_returns_original_call_id(monkeypatch):
    from app.training_plans import SessionNotFound

    history = Mock(side_effect=SessionNotFound("private owner details"))
    monkeypatch.setattr("app.coach.tool_loop.list_records", history)
    model = Mock()

    def respond(messages):
        if not isinstance(messages[-1], ToolMessage):
            return AIMessage(content="", tool_calls=[call("get_my_training_history", {"session_id": 999}, 9)])
        error = messages[-1]
        assert error.tool_call_id == "call-9"
        assert error.status == "error"
        assert "private owner details" not in error.content
        return AIMessage(content="done")

    model.bind_tools.return_value.invoke.side_effect = respond
    result = run_read_loop(model, MagicMock(), Mock(), Actor(7), {})
    assert result["status"] == "ready"
    assert result["trace"][0]["status"] == "error"
    assert "private owner details" not in str(result)
    history.assert_called_once()
