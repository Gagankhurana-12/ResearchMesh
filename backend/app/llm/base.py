from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal


@dataclass(slots=True)
class LLMMessage:
    """Single role-annotated message passed to an LLM provider."""

    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(slots=True)
class LLMResponse:
    """Normalized LLM completion output."""

    content: str
    model: str
    usage: dict[str, int] | None = None


class LLMProvider(ABC):
    """Modular LLM provider abstraction."""

    @abstractmethod
    def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int = 1200,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Generate a completion for the given conversation messages."""
