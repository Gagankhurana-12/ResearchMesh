from abc import ABC, abstractmethod

from openai import OpenAI, OpenAIError

from app.core.config import Settings, get_settings
from app.core.exceptions import ConfigurationError, ExternalServiceError


class EmbeddingProvider(ABC):
    """Abstract interface for text embedding providers."""

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embedding vectors for a list of texts in order."""

    def embed_query(self, text: str) -> list[float]:
        """Generate an embedding vector for a single query string."""
        vectors = self.embed_texts([text])
        return vectors[0]


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI text embedding provider with batched requests."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "text-embedding-3-small",
        batch_size: int = 64,
    ) -> None:
        self.model = model
        self.batch_size = batch_size
        self._client = OpenAI(api_key=api_key)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        all_embeddings: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            try:
                response = self._client.embeddings.create(
                    model=self.model,
                    input=batch,
                )
            except OpenAIError as exc:
                raise ExternalServiceError(
                    f"OpenAI embedding request failed ({type(exc).__name__})."
                ) from exc
            except Exception as exc:
                raise ExternalServiceError(
                    f"Unexpected error calling OpenAI embeddings ({type(exc).__name__})."
                ) from exc

            ordered = sorted(response.data, key=lambda item: item.index)
            all_embeddings.extend(item.embedding for item in ordered)

        return all_embeddings


def get_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Instantiate the configured embedding provider."""
    resolved = settings or get_settings()
    if not resolved.OPENAI_API_KEY:
        raise ConfigurationError(
            "OPENAI_API_KEY must be configured to generate document embeddings."
        )
    return OpenAIEmbeddingProvider(
        api_key=resolved.OPENAI_API_KEY,
        model=resolved.OPENAI_EMBEDDING_MODEL,
    )
