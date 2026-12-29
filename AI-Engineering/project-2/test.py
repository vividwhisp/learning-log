
from tools import (
    search_tool,
    weather_info_tool,
    hub_stats_tool
)

from retriever import guest_info_tool

tools = [
    guest_info_tool,
    search_tool,
    weather_info_tool,
    hub_stats_tool
]

for current_tool in tools:
    print(f"\nTool: {current_tool.name}")
    print(current_tool.args_schema.model_json_schema())
