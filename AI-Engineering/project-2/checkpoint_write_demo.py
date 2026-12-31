
import sqlite3

from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver


class TestState(TypedDict, total=False):
    progress: list[str]


def step_one(state: TestState):
    print("Executing step one...")
    return {"progress": state.get("progress", []) + ["step_one"]}


def step_two(state: TestState):
    print("Executing step two...")
    return {"progress": state.get("progress", []) + ["step_two"]}


builder = StateGraph(TestState)

builder.add_node("step_one", step_one)
builder.add_node("step_two", step_two)

builder.add_edge(START, "step_one")
builder.add_edge("step_one", "step_two")
builder.add_edge("step_two", END)


conn = sqlite3.connect(
    "checkpoint_test.sqlite",
    check_same_thread=False,
)

try:
    checkpointer = SqliteSaver(conn)
    graph = builder.compile(checkpointer=checkpointer)

    config = {
        "configurable": {
            "thread_id": "checkpoint-test-001"
        }
    }

    result = graph.invoke(
        {"progress": []},
        config=config,
    )

    print("\nFinal result:")
    print(result)

    snapshot = graph.get_state(config)

    print("\nSaved state:")
    print(snapshot.values)

    print("\nNext nodes:")
    print(snapshot.next)

finally:
    conn.close()