import os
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

You must always end your output with the following format:

Thought: I now know the final answer
Final Answer: the final answer to the original input question

Now begin! Reminder to ALWAYS use the exact characters `Final Answer:` when you provide a definitive answer. """

def get_weather(location : str) -> str:
    return f"the weather in {location} is 90 degrees Celsius. "

# messages = [
#     {"role": "system", "content": SYSTEM_PROMPT},
#     {"role": "user", "content": "What's the weather in Ahmedabad?"},
#     {"role": "assistant","content": response.choices[0].message.content + "Observation:\n" + get_weather('Ahmedabad'),}
# ]



response = client.chat.completions.create(
    model=os.environ["GROQ_MODEL"],
    messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": "What's the weather in Ahmedabad?"},
    {"role": "assistant","content": "Observation:\n" + get_weather('Ahmedabad'),},
    ],
    temperature = 0,
    max_completion_tokens= 10000,
    tool_choice="auto",
)

print(response.choices[0].message.content)

