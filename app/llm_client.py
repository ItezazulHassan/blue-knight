from dataclasses import dataclass, field
from typing import Protocol


@dataclass(slots=True)
class LLMMessage:
    role: str    # 'system' | 'user' | 'assistant'
    content: str


@dataclass(slots=True)
class LLMResponse:
    content: str
    input_tokens: int
    output_tokens: int


class LLMClient(Protocol):
    async def call(
        self, *,
        operation: str,
        request_id: str,
        messages: list[LLMMessage],
        model: str | None = None,
    ) -> LLMResponse: ...


@dataclass
class InMemoryLLMClient:
    call_count: int = field(default=0, init=False)
    _raise: Exception | None = field(default=None, init=False)

    def set_failure(self, exc: Exception) -> None:
        self._raise = exc

    async def call(
        self, *,
        operation: str,
        request_id: str,
        messages: list[LLMMessage],
        model: str | None = None,
    ) -> LLMResponse:
        if self._raise:
            raise self._raise
        self.call_count += 1
        last_user = next(m for m in reversed(messages) if m.role == "user")
        return LLMResponse(
            content=last_user.content.upper(),
            input_tokens=len(last_user.content),
            output_tokens=len(last_user.content),
        )
