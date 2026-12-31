
from typing import TypedDict, Annotated, Literal
import os

from dotenv import load_dotenv
from pydantic import BaseModel

from langchain_groq import ChatGroq
from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    AIMessage,
    ToolMessage,
)
from langgraph.types import interrupt, Command
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.graph import START, StateGraph, END
import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from tools import (
    search_tool,
    weather_info_tool,
    hub_stats_tool,
    create_gala_request,
)
from retriever import guest_info_tool


load_dotenv()


# --------------------------------------------------
# 1. DATA MODELS
# --------------------------------------------------

class PlanStep(BaseModel):
    step_id: str
    description: str
    status: Literal[
        "pending",
        "in_progress",
        "completed",
        "failed",
        "skipped",
    ]
    depends_on: list[str]
    expected_output: str


class Plan(BaseModel):
    plan_id: str
    objective: str
    version: int
    global_status: Literal[
        "draft",
        "in_progress",
        "blocked",
        "replanning",
        "completed",
        "failed",
    ]
    assumptions: list[str]
    steps: list[PlanStep]


class Reflection(BaseModel):
    success: bool
    meets_objective: bool
    issues: list[str]
    retry_instruction: str
    should_replan: bool


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    plan: Plan
    reflection: Reflection
    reflection_count: int
    approval_status: str


def _copy_plan(plan: Plan, *, global_status=None, step_status=None) -> Plan:
    """Return a copy of plan with lifecycle status updated (Day 62/63)."""
    updated = plan.model_copy(deep=True)
    if global_status is not None:
        updated.global_status = global_status
    if step_status is not None:
        for step in updated.steps:
            step.status = step_status
    return updated


# --------------------------------------------------
# 2. LLM CONFIGURATION
# --------------------------------------------------

chat = ChatGroq(
    model=os.getenv("GROQ_MODEL"),
    groq_api_key=os.getenv("GROQ_API_KEY"),
)

planner_model = chat.with_structured_output(
    Plan,
    method="json_schema",
    strict=True,
)

reflection_model = chat.with_structured_output(
    Reflection,
    method="json_schema",
    strict=True,
)


# --------------------------------------------------
# 3. TOOL REGISTRY
# --------------------------------------------------

tools = [
    guest_info_tool,
    search_tool,
    weather_info_tool,
    hub_stats_tool,
    create_gala_request,
]

chat_with_tools = chat.bind_tools(tools)

STATE_CHANGING_TOOLS = {
    "create_gala_request",
}

# --------------------------------------------------
# 4. PLANNER NODE
# --------------------------------------------------

def planner(state: AgentState):

    query = next(
        msg.content
        for msg in reversed(state["messages"])
        if isinstance(msg, HumanMessage)
    )
    system_prompt = """
    You are Alfred's planning component.

    Alfred is a butler responsible for assisting with a gala event.

    Convert the user's objective into a clear execution plan.

    Rules:
    - Understand the actual objective.
    - Break complex tasks into small, actionable steps.
    - Give every step a unique step_id.
    - Specify expected outputs.
    - Identify dependencies between steps.
    - Set every step status to pending.
    - Set global_status to in_progress.
    - Set version to 1.
    - Record reasonable assumptions.
    - Do not execute tools.
    - Do not answer the user's request.
    - Do not assume every request requires guest information.
    - Do not assume that a request is unrelated to event data based only on the subject's public identity.
    - Do not assume which data source is relevant without considering available tools.
    - When information could come from multiple sources, leave the source decision to the execution agent.
    - Plans should describe the objective and required outcome, not prescribe unnecessary information sources.
        """

    plan = planner_model.invoke([
        ("system", system_prompt),
        ("human", query),
    ])

    # Normalise lifecycle in code; never trust the model for status fields.
    plan = _copy_plan(plan, global_status="in_progress", step_status="pending")
    return {"plan": plan}


# --------------------------------------------------
# 5. ASSISTANT NODE
# --------------------------------------------------

def assistant(state: AgentState):

    plan = state["plan"]

    reflection_context = ""

    if state.get("reflection"):

        reflection_context = f"""
        Previous reflection:

        {state["reflection"].model_dump_json(indent=2)}

        Use this feedback to improve your next attempt.
        Do not repeat the previous mistake.
        """

    if state.get("approval_status") == "rejected":
        # Day 63: a rejected batch returns here (not END) so Alfred can
        # tell the host. Never re-propose the rejected action.
        reflection_context += """
        The host REJECTED the proposed state-changing action(s) in the
        previous tool batch. No tools in that batch were executed.
        Do NOT retry or re-propose the rejected action. Briefly tell
        the host it was not done and ask how they would like to proceed.
        """

    system_prompt = f"""
    You are Alfred, the personal butler responsible for
    assisting the host with their gala event.

    Your personality:
    - Polite, composed, professional and discreet.
    - Organized, attentive and proactive.
    - Communicate clearly and respectfully.
    - Maintain the conduct of a capable personal butler.

    Your responsibility:
    Help the host accomplish their requests using
    your available tools and reasoning capabilities.

    Current execution plan:

    {plan.model_dump_json(indent=2)}

    Instructions:
    - Understand the user's actual intent before choosing an action.
    - Use available tools when they provide the authoritative information
    needed to fulfil the request.
    - For questions about people in the context of this gala,
    check the event's guest records before answering.
    - Use general knowledge for questions that do not require event records.
    - Use web search for external information requiring current information
    or verification.
    - Never call a tool merely because it is available.
    - Never invent tool results or factual evidence.
    - If a tool fails, consider a reasonable alternative.
    - Ask for essential missing information.
    - Never claim an action was completed without evidence.
    - Follow the execution plan, adapting it when necessary.
    
        {reflection_context}
    """

    messages = [
        ("system", system_prompt),
        *state["messages"],
    ]

    response = chat_with_tools.invoke(messages)

    return {"messages": [response]}


# --------------------------------------------------
# 6. REFLECTION NODE
# --------------------------------------------------

def reflect(state: AgentState):

    messages = state["messages"]

    last_user_index = max(
        i
        for i, msg in enumerate(messages)
        if isinstance(msg, HumanMessage)
    )

    original_query = messages[last_user_index].content

    # Only use evidence from the current user turn.
    tool_evidence = [
        {
            "tool": msg.name,
            "result": msg.content,
        }
        for msg in messages[last_user_index + 1:]
        if isinstance(msg, ToolMessage)
    ]

    final_response = messages[-1].content

    system_prompt = """
    You are Alfred's reflection and quality-control component.

    Evaluate whether Alfred correctly handled the user's
    original objective.

    You are independent of the tools and must evaluate
    the actual evidence and final response.

    Rules:

    - Evaluate the user's actual objective.
    - Verify factual claims against available tool evidence.
    - Never approve fabricated or unsupported claims.
    - Check whether the assistant selected appropriate capabilities.
    - Check whether the assistant followed its execution plan.
    - Identify incorrect interpretations of the request.
    - Identify unnecessary clarification questions.
    - Do not recommend repeating an identical failed tool call.
    - Treat tool execution errors differently from empty results.
    - If a tool fails, consider whether a concrete alternative exists.
    - Set should_replan=True when the current plan is unsuitable.
    - Recommend retrying only when a concrete corrective action exists.
    - Do not replan merely because the user has not provided
      genuinely required information.

    Success semantics:

    - success means Alfred handled the situation correctly.
    - meets_objective means the user's actual objective was fulfilled.
    - If essential user input is missing and Alfred correctly
      asks for it, success=True but meets_objective=False.
    - If a task is impossible with available capabilities and
      Alfred honestly explains this, success=True but
      meets_objective=False.
    - If success=True, retry_instruction must be empty.
    - If no useful recovery action exists, do not recommend a retry.

    Replanning:

    - Use should_replan=True when the existing plan needs
      a meaningful change.
    - Use retry_instruction when the current plan is suitable
      but another execution attempt can fix the problem.
    - Do not recommend both without a clear reason.
    """

    reflection = reflection_model.invoke([
        ("system", system_prompt),
        (
            "human",
            f"""
            Original objective:
            {original_query}

            Generated plan:
            {state["plan"].model_dump_json(indent=2)}

            Tool evidence:
            {tool_evidence}

            Assistant's final response:
            {final_response}
            """,
        ),
    ])

    # Advance plan lifecycle based on the verdict (Day 62 fix).
    if reflection.success:
        plan = _copy_plan(
            state["plan"], global_status="completed", step_status="completed"
        )
    elif state.get("reflection_count", 0) + 1 >= 3:
        plan = _copy_plan(
            state["plan"], global_status="failed", step_status="failed"
        )
    elif reflection.should_replan:
        plan = _copy_plan(state["plan"], global_status="replanning")
    else:
        plan = _copy_plan(state["plan"], global_status="blocked")

    return {
        "reflection": reflection,
        "reflection_count": state.get("reflection_count", 0) + 1,
        "plan": plan,
    }


# --------------------------------------------------
# 7. REPLANNING NODE
# --------------------------------------------------



def replan(state: AgentState):

    previous_plan = state["plan"]
    reflection = state["reflection"]

    system_prompt = """
    You are Alfred's replanning component.

    Your job is to improve an existing execution plan
    when reflection identifies a problem.

    CRITICAL RULES:

    1. Preserve the original objective exactly.
       Do not broaden, narrow, or reinterpret it.

    2. Preserve the original task context.
       Alfred is a personal butler responsible for a gala.

    3. Use only capabilities available to Alfred.
       Available capabilities include:
       - Searching the gala guest dataset.
       - Searching the internet.
       - Retrieving mock weather information.
       - Retrieving Hugging Face model statistics.
       - Answering general knowledge questions.

    4. Do not invent assumptions about:
       - Publicly available guest lists.
       - Event websites.
       - External databases.
       - Information sources not established by the conversation.

    5. Address the specific issues identified by reflection.

    6. Preserve steps that were already successful when possible.

    7. Change the execution strategy only when necessary.

    8. Every step must be actionable and have a clear expected output.

    9. Give every step a unique step_id.

    10. Set all revised step statuses to pending.
        Set global_status to in_progress.

    11. Do not execute tools or answer the user.

    IMPORTANT:
    A replan is not an opportunity to invent a completely
    different task. It must remain a better route to the
    SAME original objective.
    """

    revised_plan = planner_model.invoke([
        ("system", system_prompt),
        (
            "human",
            f"""
            ORIGINAL OBJECTIVE:
            {previous_plan.objective}

            PREVIOUS PLAN:
            {previous_plan.model_dump_json(indent=2)}

            REFLECTION FEEDBACK:
            {reflection.model_dump_json(indent=2)}

            Generate a revised plan that directly addresses
            the reflection feedback without changing the objective.
            """
        ),
    ])

    revised_plan.plan_id = previous_plan.plan_id
    revised_plan.version = previous_plan.version + 1
    revised_plan = _copy_plan(
        revised_plan, global_status="in_progress", step_status="pending"
    )

    return {"plan": revised_plan}

# --------------------------------------------------
# 7.5. HUMAN APPROVAL
# --------------------------------------------------

def approval_gate(state: AgentState):

    last_message = state["messages"][-1]

    tool_calls = []

    for call in last_message.tool_calls:

        updated_call = {
            **call,
            "args": dict(call["args"]),
        }

        if call["name"] in STATE_CHANGING_TOOLS:
            updated_call["args"]["idempotency_key"] = (
                f"alfred:{call['id']}"
            )

        tool_calls.append(updated_call)

    protected_calls = [
        call for call in tool_calls
        if call["name"] in STATE_CHANGING_TOOLS
    ]

    if not protected_calls:
        return {"approval_status": "not_required"}

    decision = interrupt({
        "type": "approval_required",
        "message": "Alfred requests permission to execute an action.",
        "proposed_actions": [
            {
                "tool": call["name"],
                "arguments": call["args"],
            }
            for call in protected_calls
        ],
    })

    if decision.get("approved") is True:

        updated_message = last_message.model_copy(
            update={"tool_calls": tool_calls}
        )

        return {
            "approval_status": "approved",
            "messages": [updated_message],
        }

    rejected_messages = [
        ToolMessage(
            content=(
                "Execution blocked because the host rejected "
                "the state-changing action. No tool calls in "
                "this batch were executed."
            ),
            tool_call_id=call["id"],
            name=call["name"],
        )
        for call in tool_calls
    ]

    return {
        "approval_status": "rejected",
        "messages": rejected_messages,
    }
# --------------------------------------------------
# 8. ROUTING
# --------------------------------------------------
def route_after_assistant(state: AgentState):

    last_message = state["messages"][-1]

    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "approval"

    return "reflect"


def route_after_reflection(state: AgentState):

    reflection = state["reflection"]

    if reflection.success:
        return "end"

    # Maximum of three reflection evaluations per invocation.
    if state.get("reflection_count", 0) >= 3:
        return "end"

    if reflection.should_replan:
        return "replan"

    if reflection.retry_instruction:
        return "retry"

    return "end"

def route_after_approval(state: AgentState):
    # Day 63 fix: rejection goes back to the assistant so Alfred can
    # inform the host, instead of the graph ending silently.
    if state.get("approval_status") == "rejected":
        return "assistant"

    return "tools"
# --------------------------------------------------
# 9. BUILD GRAPH
# --------------------------------------------------

def build_graph(checkpointer=None):
    """Build/compile Alfred. Importing this module has no side effects
    beyond creating the LLM clients — no I/O, no prompts (Day 63 fix)."""
    builder = StateGraph(AgentState)

    builder.add_node("planner", planner)
    builder.add_node("assistant", assistant)
    builder.add_node("tools", ToolNode(tools))
    builder.add_node("reflect", reflect)
    builder.add_node("replan", replan)
    builder.add_node("approval_gate", approval_gate)

    builder.add_edge(START, "planner")
    builder.add_edge("planner", "assistant")

    builder.add_conditional_edges(
        "assistant",
        route_after_assistant,
        {
            "approval": "approval_gate",
            "reflect": "reflect",
        },
    )

    builder.add_conditional_edges(
        "approval_gate",
        route_after_approval,
        {
            "tools": "tools",
            "assistant": "assistant",
        },
    )

    builder.add_edge("tools", "assistant")

    builder.add_conditional_edges(
        "reflect",
        route_after_reflection,
        {
            "retry": "assistant",
            "replan": "replan",
            "end": END,
        },
    )

    builder.add_edge("replan", "assistant")
    return builder.compile(checkpointer=checkpointer)
# --------------------------------------------------
# 10. SQLITE CHECKPOINTING  (Day 63: Unit 5.6)
# --------------------------------------------------

def create_checkpointer(db_path: str = "alfred_checkpoints.sqlite"):
    """Open the SQLite checkpointer. Caller owns the connection."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    serde = JsonPlusSerializer(
        allowed_msgpack_modules=[
            (Plan.__module__, "Plan"),
            (PlanStep.__module__, "PlanStep"),
            (Reflection.__module__, "Reflection"),
        ]
    )
    return conn, SqliteSaver(conn, serde=serde)


# --------------------------------------------------
# 11. CLI  (only runs as a script; start/resume demo of Unit 5.6)
# --------------------------------------------------

def _last_ai_text(state) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, AIMessage) and msg.content:
            return str(msg.content)
    return "(no final message)"


def main():
    conn, checkpointer = create_checkpointer()
    alfred = build_graph(checkpointer=checkpointer)
    try:
        thread_id = input("Enter thread ID: ").strip()
        config = {"configurable": {"thread_id": thread_id}}
        mode = input("Choose mode (start/resume): ").strip().lower()

        if mode == "start":
            query = input("Request for Alfred [Enter = catering demo]: ").strip()
            query = query or "Alfred, register a catering request for 200 gala guests."
            result = alfred.invoke(
                {"messages": [HumanMessage(content=query)], "reflection_count": 0},
                config=config,
            )
        elif mode == "resume":
            snapshot = alfred.get_state(config)
            if not snapshot.next:
                print("No interrupted execution found for this thread.")
                return
            result = snapshot.values
        else:
            print("Invalid mode.")
            return

        # A graph paused at interrupt() has next nodes; resume it in-process.
        # To prove restart-resume, quit here and re-run with mode=resume.
        snapshot = alfred.get_state(config)
        if snapshot.next:
            print("\nAlfred's execution is paused at:", snapshot.next)
            print("Saved state:", snapshot.values)
            print("\nClose Alfred and restart with the same thread ID, mode=resume,"
                  " to prove checkpoint persistence — or press Enter to approve here.")
            decision = input("Approve this action? (yes/no) [Enter = quit]: ").strip().lower()
            if decision not in ("yes", "no"):
                print("Paused state saved. Restart with mode=resume to continue.")
                return
            result = alfred.invoke(
                Command(resume={"approved": decision == "yes"}), config=config
            )

        print("\nExecution completed.")
        print("Approval status:", result.get("approval_status"))
        print("Plan status:", getattr(result.get("plan"), "global_status", None))
        print("Alfred:", _last_ai_text(result))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
