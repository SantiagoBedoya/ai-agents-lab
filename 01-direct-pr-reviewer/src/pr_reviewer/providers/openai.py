import os
from collections.abc import Sequence
from typing import Any

from openai import OpenAI, OpenAIError
from pydantic import BaseModel

from ..llm import LLMResponse, ToolCall

_DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
_DEFAULT_TEMPERATURE = 0.0


class OpenAILLM:
    def __init__(
        self,
        model: str | None = None,
        temperature: float | None = None,
        client: OpenAI | None = None,
    ) -> None:
        self.model = model or os.getenv("OPENAI_MODEL", _DEFAULT_OPENAI_MODEL)
        if temperature is None:
            raw_temperature = os.getenv("LLM_TEMPERATURE")
            if raw_temperature is None:
                temperature = _DEFAULT_TEMPERATURE
            else:
                try:
                    temperature = float(raw_temperature)
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid LLM_TEMPERATURE value: {raw_temperature!r}"
                    ) from exc
        self.temperature = temperature
        try:
            self._client = client or OpenAI()
        except OpenAIError as exc:
            raise RuntimeError(f"Could not initialize OpenAI client: {exc}") from exc

    def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
        response_schema: type[BaseModel] | None = None,
    ) -> LLMResponse:
        request: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": self.temperature,
        }
        if tools:
            request["tools"] = list(tools)
            request["tool_choice"] = "auto"

        try:
            if response_schema is not None:
                completion = self._client.chat.completions.parse(
                    **request, response_format=response_schema
                )
            else:
                completion = self._client.chat.completions.create(**request)
        except OpenAIError as exc:
            raise RuntimeError(f"OpenAI API error: {exc}") from exc

        message = completion.choices[0].message
        tool_calls = tuple(
            ToolCall(
                id=call.id,
                name=call.function.name,
                arguments=call.function.arguments,
            )
            for call in (message.tool_calls or [])
        )
        return LLMResponse(content=message.content, tool_calls=tool_calls)
