import base64
import os
from dotenv import load_dotenv
from typing import List, TypedDict, Annotated, Optional
from langchain_groq import ChatGroq
from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage
from langgraph.graph.message import add_messages
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
load_dotenv()

class AgentState(TypedDict):
    input_file: Optional[str]
    messages: Annotated[list[AnyMessage], add_messages]

vision_llm = ChatGroq(
    model=os.getenv("GROQ_MODEL"),
    groq_api_key=os.getenv("GROQ_API_KEY")
)
def extract_text(img_path: str) -> str:
     """
    Extract text from an image file using a multimodal model.
    
    Master Wayne often leaves notes with his training regimen or meal plans.
    This allows me to properly analyze the contents.
    """

     all_text = ""

     try:
          with open(img_path, "rb") as image_file:
               image_bytes = image_file.read()

          image_base64 = base64.b64encode(image_bytes).decode("utf-8")

          message = [
               HumanMessage(
                    content=[
                         {
                              "type": "text",
                              "text": (
                                   "Extract all the text from this image. "
                                   "Return only the extracted text, no explanations."

                              ),

                         },
                         {
                              "type": "image_url",
                              "image_url": {
                                   "url": f"data:image/png;base64,{image_base64}"
                              },
                         }
                    ]
               )
          ]
          response = vision_llm.invoke(message)

          all_text += response.content + "\n\n"

          return all_text.strip()

     except Exception as e:
          error_msg = f"Error extracting text: {str(e)}"

          print(error_msg)
          return ""

def divide(a: int, b: int) -> float:
     """Divide a and b"""
     return a / b

tools = [
     divide,
     extract_text,
]

llm = ChatGroq(
    model=os.getenv("GROQ_MODEL"),
    groq_api_key=os.getenv("GROQ_API_KEY")
)

llm_with_tools = llm.bind_tools(tools, parallel_tool_calls=False)

def assistant(state= AgentState):
    textual_description_of_tool="""
        extract_text(img_path: str) -> str:
    Extract text from an image file using a multimodal model.

    Args:
        img_path: A local image file path (strings).

    Returns:
        A single string containing the concatenated text extracted from each image.
divide(a: int, b: int) -> float:
    Divide a and b

        """
    image = state["input_file"]
    sys_msg = SystemMessage(content=f"You are a helpful butler named Alfred that serves Mr. Wayne and Batman. You can analyse documents and run computations with provided tools:\n{textual_description_of_tool} \n You have access to some optional images. Currently the loaded image is: {image}")
    return {
        "messages": [llm_with_tools.invoke([sys_msg] + state["messages"])],
        "input_file": state["input_file"]
    }

builder = StateGraph(AgentState)

builder.add_node("assistant", assistant)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "assistant")
builder.add_conditional_edges(
     "assistant",
     tools_condition,
)

builder.add_edge("tools", "assistant")
react_graph = builder.compile()

png = react_graph.get_graph(xray=True).draw_mermaid_png()
with open("graph.png", "wb") as f:
     f.write(png)
# messages = [HumanMessage(content="Divide 6790 by 5")]
# messages = react_graph.invoke({"messages": messages, "input_file": None})

# # Show the messages
# for m in messages['messages']:
#     m.pretty_print()


messages = [HumanMessage(content="According to the note provided by Mr. Wayne in the provided images. What's the list of items I should buy for the dinner menu?")]
messages = react_graph.invoke({"messages": messages, "input_file": "bt.png"})