from typing import Any

from groq import Groq, GroqError

from app.core.config import Settings, get_settings
from app.core.exceptions import ConfigurationError, ExternalServiceError
from app.llm.base import LLMMessage, LLMProvider, LLMResponse


class GroqLLMProvider(LLMProvider):
    """Groq API implementation of LLMProvider."""

    def __init__(self, *, api_key: str, model: str = "llama-3.3-70b-versatile") -> None:
        self.model = model
        self._client = Groq(api_key=api_key)

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int = 1200,
        json_mode: bool = False,
    ) -> LLMResponse:
        payload_messages = [
            {"role": msg.role, "content": msg.content} for msg in messages
        ]
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": payload_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            completion = self._client.chat.completions.create(**kwargs)
        except GroqError as exc:
            raise ExternalServiceError(
                f"Groq LLM request failed ({type(exc).__name__})."
            ) from exc
        except Exception as exc:
            raise ExternalServiceError(
                f"Unexpected error calling Groq LLM ({type(exc).__name__})."
            ) from exc

        choice = completion.choices[0] if completion.choices else None
        content = choice.message.content if choice and choice.message else ""
        if not content:
            raise ExternalServiceError("Groq LLM returned an empty response.")

        usage_dict: dict[str, int] | None = None
        if getattr(completion, "usage", None) is not None:
            usage_dict = {
                "prompt_tokens": int(getattr(completion.usage, "prompt_tokens", 0) or 0),
                "completion_tokens": int(
                    getattr(completion.usage, "completion_tokens", 0) or 0
                ),
                "total_tokens": int(getattr(completion.usage, "total_tokens", 0) or 0),
            }

        return LLMResponse(
            content=content,
            model=getattr(completion, "model", None) or self.model,
            usage=usage_dict,
        )


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Instantiate the configured LLM provider."""
    resolved = settings or get_settings()
    if not resolved.GROQ_API_KEY:
        raise ConfigurationError(
            "GROQ_API_KEY must be configured to run research Q&A."
        )
    return GroqLLMProvider(
        api_key=resolved.GROQ_API_KEY,
        model=resolved.GROQ_MODEL,
    )
