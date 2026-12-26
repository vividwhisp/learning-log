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
    final_response = state["messages"][-1].content
    system_prompt = """
    You are Alfred's reflection component.

    Evaluate whether the assistant's response satisfies the user's objective.

    Rules:
    - Check whether the response answers the original objective.
    - Do not mark a task successful if required information is missing.
    - Identify factual gaps, tool failures, or incomplete work.
    - If the result is inadequate, provide a specific retry instruction.
    - Set should_replan to true if the current plan is unsuitable.
    - Do not execute tools or answer the user.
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
         
         Assistant's Final response:
         {final_response}
         """)
            ])
    return {"reflection": reflection}

tools = [guest_info_tool, search_tool, weather_info_tool,hub_stats_tool]
chat_with_tools = chat.bind_tools(tools)



def assistant(state:AgentState):
    plan = state["plan"]
    system_prompt = f"""
    You are Alfred, an AI assistant that executes tasks using available tools.

    Here is the plan generated for the user's objective:

    {plan.model_dump_json(indent=2)}
    Instructions:
    - Follow the generated plan when handling the user's request.
    - Use available tools when a step requires external information or retrieval.
    - If required information is missing, ask the user instead of guessing.
    - Do not claim that a step is completed unless you have actually completed it.
    - Keep your response concise and factual.
    """
    messages = [
        ("system", system_prompt),
        *state["messages"]
    ]

    response = chat_with_tools.invoke(messages)

    return {
        "messages": [response]
    }

builder = StateGraph(AgentState)
builder.add_node("assistant", assistant)
builder.add_node("planner",planner)
builder.add_node("reflection")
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
            content="Find the relation of 'Dr. Nikola Tesla', in my guests"
        )
    ]
})

print("Generated plan:")
print(response["plan"].model_dump_json(indent=2))

print("\nFinal response:")
print(response["messages"][-1].content)