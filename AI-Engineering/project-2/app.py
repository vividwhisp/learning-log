from typing import TypedDict, Annotated, Literal
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage, HumanMessage, AIMessage, ToolMessage
from langgraph.prebuilt import ToolNode
from langgraph.graph import START, StateGraph, END
from langgraph.prebuilt import tools_condition
from langchain_groq import ChatGroq
import os
import re
import uuid
from pydantic import BaseModel
from tools import search_tool, weather_info_tool, hub_stats_tool
from retriever import guest_info_tool
from dotenv import load_dotenv
load_dotenv()

class PlanStep(BaseModel):
    step_id: str
    description: str
    status : Literal["pending", "in_progress","completed", "failed", "skipped"]
    depends_on: list[str]
    expected_output: str

class Plan(BaseModel):
    plan_id: str
    objective: str
    version : int
    global_status: Literal["draft", "in_progress", "blocked", "replanning", "completed", "failed"]
    assumptions: list[str]
    steps: list[PlanStep]

class Reflection(BaseModel):
    success: bool
    meets_objective: bool
    issues: list[str]
    retry_instruction: str
    should_replan: bool

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    plan: Plan | None
    reflection: Reflection | None
    retry_count : int

chat = ChatGroq(
    model=os.getenv("GROQ_MODEL"),
    groq_api_key=os.getenv("GROQ_API_KEY"),
    
)
planner_model = chat.with_structured_output(
    Plan,
    method="json_schema",
    strict=True
)
reflection_model = chat.with_structured_output(
    Reflection,
    method="json_schema",
    strict=True
)
guest_retriever_chat = chat.bind_tools(
    [guest_info_tool],
    tool_choice="required"
)

def planner(state: AgentState):
    query = state["messages"][-1].content

    system_prompt = """
    You are Alfred's planning component.

    Convert the user's objective into a sequence of
    small, actionable steps.

    Rules:
    - Create a clear objective.
    - Break complex tasks into executable steps.
    - Give every step a unique step_id.
    - Specify the expected output of every step.
    - Identify dependencies between steps.
    - Set every step status to pending.
    - Set global_status to draft.
    - Set version to 1.
    - Record reasonable assumptions.
    - Do not execute tools or answer the user's query.
    """

    plan = planner_model.invoke([
        ("system", system_prompt),
        ("human", query)
    ])

    return {"plan": plan}

def reflect(state: AgentState):
    original_query = next(
        msg.content
        for msg in state["messages"]
        if isinstance(msg, HumanMessage)
    )
    tool_evidence = [
    msg.content
    for msg in state["messages"]
    if isinstance(msg, ToolMessage)
   ]
    final_response = state["messages"][-1].content
    system_prompt = """
    You are Alfred's reflection component.

    Evaluate whether the assistant handled the user's original objective
    correctly, using the actual tool evidence and final response.

    Rules:
    - Evaluate the original user request, not just whether a tool was called.
    - Verify factual claims against available evidence.
    - Never approve unsupported claims or fabricated results.
    - A task can be successfully handled even if the requested information
    is unavailable.
    - If required user input is missing, asking the user for it counts
    as successful handling.
    - Do not recommend retries when waiting for user input is necessary.
    - Do not recommend repeating an identical tool call when it has
    already failed or produced insufficient evidence.
    - Recommend retrying only when a concrete alternative action exists.
    - Set should_replan=True when the current plan is unsuitable.
    - Distinguish between a task being incomplete and the assistant
    handling the situation correctly.
    - Verify that the assistant interpreted the user's original request correctly.
    - Do not accept an unrelated clarification question as successful handling.
    - Before asking for additional information, determine whether the
    available tools can already address the request.
    - Do not request personal information unless it is genuinely
    necessary for the requested task.
    - Asking for clarification counts as successful only when essential
    information is genuinely missing.
    - A response must address the user's actual objective, not a different
    objective invented by the assistant.
    - Evaluate whether the assistant used the appropriate available tool
    when tool usage was necessary.
    """

    reflection = reflection_model.invoke([
        ("system", system_prompt),
        (
         "human",
         f"""
         Original objective:
         {original_query}
         
         Generated plan:
         {state['plan'].model_dump_json(indent=2)}
         
         Tool Evidence:
         {tool_evidence}

        Assistant's Final response:
        {final_response}
         """)
            ])
    return {"reflection": reflection,
            "retry_count": state.get("retry_count", 0) + 1}

tools = [guest_info_tool, search_tool, weather_info_tool,hub_stats_tool]
chat_with_tools = chat.bind_tools(tools)



def assistant(state: AgentState):
    plan = state["plan"]

    original_query = next(
        msg.content
        for msg in state["messages"]
        if isinstance(msg, HumanMessage)
    )

    # Detect a quoted guest name for this test.
    match = re.search(r"""['"]([^'"]+)['"]""", original_query)
    guest_name = match.group(1) if match else None

    # Check whether the guest tool was already called
    # during this request.
    last_user_index = max(
        i for i, msg in enumerate(state["messages"])
        if isinstance(msg, HumanMessage)
    )

    guest_tool_used = any(
        isinstance(msg, ToolMessage)
        and msg.name == "guest_info_retriever"
        for msg in state["messages"][last_user_index + 1:]
    )

    reflection_context = ""

    if state.get("reflection"):
        reflection_context = f"""
        Previous reflection:
        {state['reflection'].model_dump_json(indent=2)}

        Follow the retry instruction.
        Do not repeat the previous mistake.
        """

    system_prompt = f"""
    You are Alfred, an AI assistant.

    Generated plan:
    {plan.model_dump_json(indent=2)}

    Instructions:
    - Follow the plan.
    - Never invent guest information.
    - Use retrieved evidence when answering guest questions.
    - If a guest is not found, say so.
    - If the user has not provided a guest name, ask for it.
    - Do not claim a task is complete without evidence.
    - If the requested record is absent from the retrieved evidence,
    do not recommend repeating the same retrieval.
    - Treat missing source data as an unrecoverable issue unless
    another search strategy or new information is available.
    - Do not retry merely to produce a different answer.
    - Interpret the user's request according to the available tools and
    their documented capabilities.
    - Do not invent a different task when the request is ambiguous.
    - For questions about a person's relation to a guest, use the
    guest information retriever.
    - If the guest is absent from the retrieved records, report that
    the guest was not found.

    Guest name to look up: {guest_name}

    Previous feedback:
    {reflection_context}
    """

    messages = [
        ("system", system_prompt),
        *state["messages"]
    ]

    # Force retrieval when we have a named guest
    # and have not retrieved that guest yet.
    if guest_name and not guest_tool_used:
        response = guest_retriever_chat.invoke(messages)
    else:
        response = chat_with_tools.invoke(messages)

    return {"messages": [response]}

builder = StateGraph(AgentState)
builder.add_node("assistant", assistant)
builder.add_node("planner",planner)
builder.add_node("tools", ToolNode(tools))
builder.add_node("reflect", reflect)

builder.add_edge(START, "planner")
builder.add_edge("planner","assistant")

def route_after_assistant(state: AgentState):
    last_message = state["messages"][-1]

    if last_message.tool_calls:
        return "tools"

    return "reflect"
def route_after_reflection(state: AgentState):
    reflection = state["reflection"]

    if reflection.success:
        return "end"
    if not reflection.retry_instruction:
        return "end"
    
    if state["retry_count"] <= 3:
        return "end"

    return "retry"

builder.add_conditional_edges(
    "assistant",
    route_after_assistant,
    {
        "tools": "tools",
        "reflect": "reflect"
    }
)

builder.add_edge("tools", "assistant")
builder.add_conditional_edges(
    "reflect",
    route_after_reflection,
    {
        "retry":"assistant",
        "end": END
    }
                            
    )
alfred = builder.compile()
response = alfred.invoke({
    "messages": [
        HumanMessage(
            content="Find the relation of 'Ada Lovelace'"
        )
    ],
    "retry_count": 0
})

# print("Generated plan:")
# print(response["plan"].model_dump_json(indent=2))

print("\nFinal response:")
print(response["messages"][-1].content)

print("\nReflection:")
print(response["reflection"].model_dump_json(indent=2))

print("\n--- EXECUTION TRACE ---")

for message in response["messages"]:
    print("\n", type(message).__name__)
    print("Content:", message.content)

    if isinstance(message, AIMessage) and message.tool_calls:
        print("Tool calls:", message.tool_calls)

print("\nRetry count:", response["retry_count"])

print("\nReflection:")
print(response["reflection"].model_dump_json(indent=2))