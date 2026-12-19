import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel

_DEFAULT_PROVIDER = "openai"


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class LLMResponse:
    content: str | None
    tool_calls: tuple[ToolCall, ...] = ()


class LLM(Protocol):
    def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
        response_schema: type[BaseModel] | None = None,
    ) -> LLMResponse: ...


def _load_openai(
    model: str | None, temperature: float | None, reasoning_effort: str | None
) -> LLM:
    from .providers.openai import OpenAILLM

    return OpenAILLM(
        model=model,
        temperature=temperature,
        reasoning_effort=reasoning_effort,
    )


_PROVIDERS: dict[
    str, Callable[[str | None, float | None, str | None], LLM]
] = {
    "openai": _load_openai,
}


def create_llm(
    provider: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
) -> LLM:
    selected = (provider or os.getenv("LLM_PROVIDER", _DEFAULT_PROVIDER)).lower()
    loader = _PROVIDERS.get(selected)
    if loader is None:
        available = ", ".join(sorted(_PROVIDERS))
        raise ValueError(f"Unknown LLM provider: {selected!r}. Available: {available}")
    return loader(model, temperature, reasoning_effort)
