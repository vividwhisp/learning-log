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


SYSTEM_PROMPT = f"""You are an AI agent that answers user questions using available tools.

AVAILABLE TOOLS:
{tool_descriptions}

You must choose the most relevant tool based on the user's request.

To call a tool, return exactly this JSON structure:
{{
    "action": "tool_name",
    "action_input": {{
        "parameter": "value"
    }}
}}

When the task is complete and no more tools are needed, return:
{{
    "action": "final_answer",
    "action_input": {{
        "answer": "Your final answer"
    }}
}}

RULES:
- Select tools based on their descriptions and the user's request.
- Use only tools listed in AVAILABLE TOOLS.
- Use the exact parameter names specified by each tool.
- Return one action at a time.
- Do not include thoughts, explanations, or markdown.
- Return valid JSON only.
- If no tool call is needed say that. Don't asnwer questions unrelated to tool calls. Just say "ask something from the tools registry".
"""


messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": "What is the time in London and the weather?"},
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
  tool = TOOLS.get(action)
  if tool is None:
     print("Unknown tool: ",action)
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

