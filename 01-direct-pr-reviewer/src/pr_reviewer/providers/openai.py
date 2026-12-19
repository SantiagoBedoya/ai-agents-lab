import os
import re
from collections.abc import Sequence
from typing import Any

from openai import OpenAI, OpenAIError
from pydantic import BaseModel

from ..llm import LLMResponse, ToolCall

_DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
_DEFAULT_TEMPERATURE = 0.0
_GPT_VERSION_RE = re.compile(r"^gpt-(\d+)(?:\.(\d+))?")
_O_SERIES_RE = re.compile(r"^o\d")


def _supports_reasoning_effort(model: str) -> bool:
    base_model = model.rsplit("/", 1)[-1].lower()
    if _O_SERIES_RE.match(base_model):
        return True
    match = _GPT_VERSION_RE.match(base_model)
    if not match:
        return False
    return int(match.group(1)) >= 5


def _requires_reasoning_effort_none(model: str) -> bool:
    base_model = model.rsplit("/", 1)[-1].lower()
    match = _GPT_VERSION_RE.match(base_model)
    if not match:
        return False
    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    return major > 5 or (major == 5 and minor >= 6)


class OpenAILLM:
    def __init__(
        self,
        model: str | None = None,
        temperature: float | None = None,
        reasoning_effort: str | None = None,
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

        raw_effort = (
            reasoning_effort
            if reasoning_effort is not None
            else os.getenv("LLM_REASONING_EFFORT")
        )
        self.reasoning_effort = (
            raw_effort.strip().lower() if raw_effort and raw_effort.strip() else None
        )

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
            if _requires_reasoning_effort_none(self.model):
                request["reasoning_effort"] = "none"
            elif (
                self.reasoning_effort is not None
                and _supports_reasoning_effort(self.model)
            ):
                request["reasoning_effort"] = self.reasoning_effort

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
