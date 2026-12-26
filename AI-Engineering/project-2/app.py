from typing import TypedDict, Annotated, Literal
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage, HumanMessage, AIMessage
from langgraph.prebuilt import ToolNode
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import tools_condition
from langchain_groq import ChatGroq
import os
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

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    plan: Plan | None

chat = ChatGroq(
    model=os.getenv("GROQ_MODEL"),
    groq_api_key=os.getenv("GROQ_API_KEY"),
    
)
planner_model = chat.with_structured_output(
    Plan,
    method="json_schema",
    strict=True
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


tools = [guest_info_tool, search_tool, weather_info_tool,hub_stats_tool]
chat_with_tools = chat.bind_tools(tools)



def assistant(state:AgentState):
    return {
        "messages": [chat_with_tools.invoke(state["messages"])],

    }

builder = StateGraph(AgentState)
builder.add_node("assistant", assistant)
builder.add_node("planner",planner)

builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "planner")
builder.add_edge("planner","assistant")
builder.add_conditional_edges(
    "assistant",
    tools_condition,
)

builder.add_edge("tools", "assistant")
alfred = builder.compile()
response = alfred.invoke({
    "messages": [
        HumanMessage(
            content="Find information about a guest and tell me their relation."
        )
    ]
})

print("Generated plan:")
print(response["plan"].model_dump_json(indent=2))

print("\nFinal response:")
print(response["messages"][-1].content)