import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from .llm import LLM, ToolCall, create_llm

ToolHandler = Callable[[dict[str, Any]], Any]


def _run_tool(call: ToolCall, handlers: dict[str, ToolHandler]) -> Any:
    handler = handlers.get(call.name)
    if handler is None:
        return {"error": f"Unknown tool: {call.name}"}
    try:
        arguments = json.loads(call.arguments or "{}")
    except json.JSONDecodeError as exc:
        return {"error": f"Invalid JSON arguments: {exc}"}
    try:
        return handler(arguments)
    except Exception as exc:
        return {"error": str(exc)}


def run_agent_loop(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    tool_handlers: dict[str, ToolHandler] | None = None,
    llm: LLM | None = None,
    response_schema: type[BaseModel] | None = None,
    max_iterations: int = 10,
) -> str:
    conversation = list(messages)
    handlers = tool_handlers or {}
    client = llm or create_llm()

    for _ in range(max_iterations):
        response = client.complete(
            conversation, tools=tools, response_schema=response_schema
        )

        assistant_message: dict[str, Any] = {
            "role": "assistant",
            "content": response.content,
        }
        if response.tool_calls:
            assistant_message["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.arguments},
                }
                for call in response.tool_calls
            ]
        conversation.append(assistant_message)

        if not response.tool_calls:
            return response.content or ""

        for call in response.tool_calls:
            conversation.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(_run_tool(call, handlers), default=str),
                }
            )

    raise RuntimeError(
        f"Agent loop exceeded {max_iterations} iterations without a final answer"
    )
