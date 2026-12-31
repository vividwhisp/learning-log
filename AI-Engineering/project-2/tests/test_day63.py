"""Day 63 (Unit 5.6) + Day 62 (5.5) consolidation tests.

No live LLM: planner/reflection models are monkeypatched with fakes,
and the approval gate is tested through a small graph that reuses the
real approval_gate / routing / ToolNode from app.py.
"""

import sqlite3

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import Command
from typing import Annotated, TypedDict

import app as alfred_app
from app import (
    Plan,
    PlanStep,
    Reflection,
    approval_gate,
    build_graph,
    create_checkpointer,
    route_after_approval,
)
from tools import create_gala_request


# ---------------------------------------------------------------- helpers

def make_plan(**over):
    base = dict(
        plan_id="p1",
        objective="register catering",
        version=1,
        global_status="draft",
        assumptions=[],
        steps=[
            PlanStep(
                step_id="s1",
                description="do it",
                status="pending",
                depends_on=[],
                expected_output="done",
            )
        ],
    )
    return Plan(**{**base, **over})


class FakeModel:
    def __init__(self, result):
        self.result = result

    def invoke(self, _messages):
        return self.result


def gala_rows(db="gala_requests.sqlite"):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT request_id, request_details FROM gala_requests").fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def build_gate_graph(checkpointer):
    """emit -> approval_gate -> (tools | assistant) -> assistant -> END.

    Reuses the real approval_gate and route_after_approval from app.py;
    only the LLM assistant is replaced by a deterministic stub.
    """

    class GateState(TypedDict, total=False):
        messages: Annotated[list, add_messages]
        approval_status: str

    def emit(state):
        return {"messages": [AIMessage(content="", tool_calls=[{
            "name": "create_gala_request",
            "args": {"request_details": "Catering for 200 guests."},
            "id": "call-1",
            "type": "tool_call",
        }])]}

    def assistant_stub(state):
        if state.get("approval_status") == "rejected":
            return {"messages": [AIMessage(content="Understood, I have not created that request.")]}
        return {"messages": [AIMessage(content="Handled.")]}

    b = StateGraph(GateState)
    b.add_node("emit", emit)
    b.add_node("approval_gate", approval_gate)
    b.add_node("tools", ToolNode([create_gala_request]))
    b.add_node("assistant", assistant_stub)
    b.add_edge(START, "emit")
    b.add_edge("emit", "approval_gate")
    b.add_conditional_edges(
        "approval_gate", route_after_approval,
        {"tools": "tools", "assistant": "assistant"},
    )
    b.add_edge("tools", "assistant")
    b.add_edge("assistant", END)
    return b.compile(checkpointer=checkpointer)


CONFIG = {"configurable": {"thread_id": "t1"}}


# ---------------------------------------------------------------- graph

def test_graph_builds_without_side_effects():
    graph = build_graph()  # no checkpointer, no prompt, no DB file
    assert "approval_gate" in graph.get_graph().nodes
    assert "prepare_hitl_test" not in graph.get_graph().nodes


# ---------------------------------------------------------------- Day 62

def test_planner_normalises_plan_lifecycle(monkeypatch):
    monkeypatch.setattr(alfred_app, "planner_model", FakeModel(make_plan()))
    out = alfred_app.planner({"messages": [HumanMessage(content="register catering")]})
    assert out["plan"].global_status == "in_progress"
    assert all(s.status == "pending" for s in out["plan"].steps)


def reflection_state(**refl_over):
    defaults = dict(success=True, meets_objective=True, issues=[],
                    retry_instruction="", should_replan=False)
    refl = Reflection(**{**defaults, **refl_over})
    state = {
        "messages": [HumanMessage(content="q"), AIMessage(content="answer")],
        "plan": make_plan(global_status="in_progress"),
        "reflection_count": 0,
    }
    return refl, state


def test_reflect_success_completes_plan(monkeypatch):
    refl, state = reflection_state()
    monkeypatch.setattr(alfred_app, "reflection_model", FakeModel(refl))
    out = alfred_app.reflect(state)
    assert out["plan"].global_status == "completed"
    assert all(s.status == "completed" for s in out["plan"].steps)
    assert alfred_app.route_after_reflection({**state, **out}) == "end"


def test_reflect_failure_blocks_and_retries(monkeypatch):
    refl, state = reflection_state(success=False, retry_instruction="use the guest tool")
    monkeypatch.setattr(alfred_app, "reflection_model", FakeModel(refl))
    out = alfred_app.reflect(state)
    assert out["plan"].global_status == "blocked"
    assert alfred_app.route_after_reflection({**state, **out}) == "retry"


# ---------------------------------------------------------------- Day 63

def test_approve_after_restart_creates_exactly_one_request(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db = str(tmp_path / "ckpt.sqlite")

    conn, saver = create_checkpointer(db)
    graph = build_gate_graph(saver)
    graph.invoke({"messages": [HumanMessage(content="register catering")]}, CONFIG)

    snapshot = graph.get_state(CONFIG)
    assert snapshot.next == ("approval_gate",)  # paused at interrupt()
    conn.close()  # simulate process restart

    conn2, saver2 = create_checkpointer(db)  # fresh checkpointer, same file/thread
    try:
        graph2 = build_gate_graph(saver2)
        result = graph2.invoke(Command(resume={"approved": True}), CONFIG)
    finally:
        conn2.close()

    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_msgs and "Request created successfully" in tool_msgs[0].content
    assert len(gala_rows()) == 1


def test_reject_skips_tools_and_returns_to_assistant(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    conn, saver = create_checkpointer(str(tmp_path / "ckpt.sqlite"))
    try:
        graph = build_gate_graph(saver)
        graph.invoke({"messages": [HumanMessage(content="register catering")]}, CONFIG)
        result = graph.invoke(Command(resume={"approved": False}), CONFIG)
    finally:
        conn.close()

    assert result["approval_status"] == "rejected"
    assert gala_rows() == []  # tool never executed
    last = result["messages"][-1]
    assert isinstance(last, AIMessage) and "have not created" in last.content


def test_idempotency_same_key_same_request_different_details_rejected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = create_gala_request.func("Catering for 200.", "k1")
    again = create_gala_request.func("Catering for 200.", "k1")
    assert "Request created successfully" in first
    assert "already exists" in again
    assert first.split(": ")[-1] == again.split(": ")[-1]  # same Request ID
    assert len(gala_rows()) == 1

    with pytest.raises(ValueError, match="already used"):
        create_gala_request.func("Catering for 300 (different).", "k1")
