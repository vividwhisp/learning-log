import os
import json
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
api = os.getenv("GROQ_API_KEY")
client = Groq(api_key=api)
SYSTEM_PROMPT = """Answer the following questions as best you can. You have access to the following tools:

get_weather: Get the current weather in a given location

The way you use the tools is by specifying a json blob.
Specifically, this json should have an `action` key (with the name of the tool to use) and an `action_input` key (with the input to the tool going here).

The only values that should be in the "action" field are:
get_weather: Get the current weather in a given location, args: {"location": {"type": "string"}}
example use :

{{
  "action": "get_weather",
  "action_input": {"location": "New York"}
}}


ALWAYS use the following format:

Question: the input question you must answer
Thought: you should always think about one action to take. Only one action at a time in this format:
Action:

$JSON_BLOB (inside markdown cell)

Observation: the result of the action. This Observation is unique, complete, and the source of truth.
(this Thought/Action/Observation can repeat N times, you should take several steps when needed. The $JSON_BLOB must be formatted as markdown and only use a SINGLE action at a time.)

YYou must respond with exactly one of these formats.

If a tool is needed, return ONLY valid JSON:
{
  "action": "get_weather",
  "action_input": {
    "location": "Ahmedabad"
  }
}

If no tool is needed, return ONLY valid JSON but with a more descriptive answer:
{
  "action": "final_answer",
  "action_input": {
    "answer": "Your answer here"
  }
}

Rules:
- No markdown fences.
- No text outside the JSON.
- Only one action per response.
- Never execute tools yourself."""
def get_weather(location : str) -> str:
    return f"thw weather in {location} is 0 degrees Celsius. "

messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": "What's the weather in Ahmedabad?"},
]



response = client.chat.completions.create(
    model=os.environ["GROQ_MODEL"],
    messages =messages,
    temperature = 0,
    max_completion_tokens= 10000,
)

output = response.choices[0].message.content

action_data = json.loads(output)

action = action_data["action"]
action_input = action_data["action_input"]

if action == "get_weather":
    result = get_weather(**action_input)
    print("Observation:", result)

messages.append({
    "role":"assistant",
    "content":output,
})

messages.append({
    "role":"user",
    "content": f"Observation: {result}\nNow decide the next action or provide your final answer with more detail."
}
)

final_response = client.chat.completions.create(
    model=os.environ["GROQ_MODEL"],
    messages=messages,
    temperature=0,
    max_completion_tokens=10000,
)
print(final_response.choices[0].message.content)
