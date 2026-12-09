import os
import json
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
api = os.getenv("GROQ_API_KEY")
client = Groq(api_key=api)
MAX_ITERATIONS = 5
def get_weather(location : str) -> str:
    return f"the weather in {location} is 0 degrees Celsius. "
def get_time(location: str) -> str:
   return f"The time is 1:30pm in {location}"

TOOLS = {
    "get_weather": {
        "function": get_weather,
        "description": "Get current weather for a location",
        "parameters": {
            "location": "string"
        }
    },
    "get_time": {
        "function": get_time,
        "description": "Get current local time for a location",
        "parameters": {
            "location": "string"
        }
    }
}
tool_descriptions = "\n".join(
    f"{name}: {tool['description']}, "
    f"arguments: {tool['parameters']}"
    for name, tool in TOOLS.items()
)
SYSTEM_PROMPT = f"""Answer the following questions as best you can. You have access to the following tools:

{tool_descriptions}
The way you use the tools is by specifying a json blob.
Specifically, this json should have an `action` key (with the name of the tool to use) and an `action_input` key (with the input to the tool going here).

The only values that should be in the "action" field are:
get_weather: Get the current weather in a given location, args:{"location": {"type": str}}"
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

You must respond with exactly one of these formats.

You have access to these tools:

{tool_descriptions}

Choose a tool whenever it is useful to answer the user's request.
Use only the tools listed above.

Return your action in the required JSON format.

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

messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": "What's the time in Ahmedabad?"},
]
for step in range(MAX_ITERATIONS):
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

  if action == "final_answer":
      print("Final Answer: ", action_input["answer"])
      break
  if action not in TOOLS:
    print("Unknown Tool: ", action)
    break
  tool = TOOLS.get(action)
  if tool is None:
     print("Unknown tool:",action)
     break
  result = tool["function"](**action_input)
  print("Obseravtion: ",result)


  messages.append({
      "role":"assistant",
      "content":output,
  })

  messages.append({
      "role":"user",
      "content": f"Observation: {result}\nNow decide the next action or provide your final answer with more detail."
  }
  )
else:
   print("Agent Stopped: Max. iterations reached")

