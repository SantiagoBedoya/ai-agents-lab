import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from .llm import LLM, ToolCall, create_llm

ToolHandler = Callable[[dict[str, Any]], Any]

_MAX_DUPLICATE_EVENTS = 2


def _validate_value(value: Any, schema: dict[str, Any], path: str) -> None:
    if "anyOf" in schema:
        for option in schema["anyOf"]:
            try:
                _validate_value(value, option, path)
                return
            except ValueError:
                continue
        raise ValueError(f"{path} does not match any allowed type")

    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} must be one of {schema['enum']}")

    expected = schema.get("type")
    if expected is None:
        return

    if expected == "null":
        if value is not None:
            raise ValueError(f"{path} must be null")
    elif expected == "string":
        if not isinstance(value, str):
            raise ValueError(f"{path} must be a string")
    elif expected == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{path} must be an integer")
        if "minimum" in schema and value < schema["minimum"]:
            raise ValueError(f"{path} must be >= {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            raise ValueError(f"{path} must be <= {schema['maximum']}")
    elif expected == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{path} must be a number")
    elif expected == "boolean":
        if not isinstance(value, bool):
            raise ValueError(f"{path} must be a boolean")
    elif expected == "array":
        if not isinstance(value, list):
            raise ValueError(f"{path} must be an array")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _validate_value(item, item_schema, f"{path}[{index}]")
    elif expected == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{path} must be an object")
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                raise ValueError(f"{path}.{name} is required")
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value) - set(properties))
            if extra:
                raise ValueError(f"{path} has unexpected field(s): {', '.join(extra)}")
        for name, item in value.items():
            property_schema = properties.get(name)
            if isinstance(property_schema, dict):
                _validate_value(item, property_schema, f"{path}.{name}")


def _call_signature(call: ToolCall) -> str:
    try:
        arguments = json.loads(call.arguments or "{}")
    except json.JSONDecodeError:
        return f"{call.name}:{call.arguments}"
    normalized = (
        json.dumps(arguments, sort_keys=True, separators=(",", ":"))
        if isinstance(arguments, dict)
        else call.arguments
    )
    return f"{call.name}:{normalized}"


def _run_tool(
    call: ToolCall,
    handlers: dict[str, ToolHandler],
    parameter_schemas: dict[str, dict[str, Any]],
) -> Any:
    handler = handlers.get(call.name)
    if handler is None:
        return {"error": f"Unknown tool: {call.name}"}
    try:
        arguments = json.loads(call.arguments or "{}")
    except json.JSONDecodeError as exc:
        return {"error": f"Invalid JSON arguments: {exc}"}
    if not isinstance(arguments, dict):
        return {"error": "Tool arguments must be a JSON object"}
    schema = parameter_schemas.get(call.name)
    if schema is not None:
        try:
            _validate_value(arguments, schema, "arguments")
        except ValueError as exc:
            return {"error": f"Invalid arguments for {call.name}: {exc}"}
    try:
        return handler(arguments)
    except Exception as exc:
        return {"error": str(exc)}


def _finalize_answer(
    client: LLM,
    conversation: list[dict[str, Any]],
    response_schema: type[BaseModel] | None,
    reason: str,
) -> str:
    conversation.append(
        {
            "role": "user",
            "content": (
                f"{reason} Do not call any tools. Use the information already "
                "gathered to produce your final answer now."
            ),
        }
    )
    response = client.complete(
        conversation, tools=None, response_schema=response_schema
    )
    if response.tool_calls or not response.content:
        raise RuntimeError(f"Agent could not produce a final answer: {reason}")
    return response.content


def run_agent_loop(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    tool_handlers: dict[str, ToolHandler] | None = None,
    llm: LLM | None = None,
    response_schema: type[BaseModel] | None = None,
    max_iterations: int = 30,
) -> str:
    if max_iterations < 1:
        raise ValueError("max_iterations must be >= 1")

    conversation = list(messages)
    handlers = tool_handlers or {}
    parameter_schemas = {
        tool["function"]["name"]: tool["function"].get("parameters", {})
        for tool in (tools or [])
        if isinstance(tool, dict) and isinstance(tool.get("function"), dict)
    }
    tool_results: dict[str, Any] = {}
    duplicate_events = 0
    client = llm or create_llm()

    for i in range(max_iterations):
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
            signature = _call_signature(call)
            if signature in tool_results:
                duplicate_events += 1
                result = tool_results[signature]
            else:
                result = _run_tool(call, handlers, parameter_schemas)
                tool_results[signature] = result

            conversation.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, default=str),
                }
            )

        if duplicate_events >= _MAX_DUPLICATE_EVENTS:
            return _finalize_answer(
                client,
                conversation,
                response_schema,
                "Repeated identical tool calls were detected.",
            )

    return _finalize_answer(
        client,
        conversation,
        response_schema,
        f"The tool-call iteration cap of {max_iterations} was reached.",
    )
