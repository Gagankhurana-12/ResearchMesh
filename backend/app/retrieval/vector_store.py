from abc import ABC, abstractmethod
from dataclasses import dataclass
import uuid

from qdrant_client import QdrantClient
from qdrant_client.http import models as qdrant_models
from qdrant_client.http.exceptions import UnexpectedResponse

from app.core.config import Settings, get_settings
from app.core.exceptions import ConfigurationError, ExternalServiceError


@dataclass(slots=True)
class ChunkVectorRecord:
    """Vector payload linking Qdrant points with PostgreSQL chunks."""

    chunk_id: uuid.UUID
    paper_id: uuid.UUID
    workspace_id: uuid.UUID
    page_number: int
    chunk_index: int
    content: str
    embedding: list[float]


@dataclass(slots=True)
class RetrievedVectorChunk:
    """Vector search hit returned from Qdrant."""

    chunk_id: uuid.UUID
    paper_id: uuid.UUID
    workspace_id: uuid.UUID
    page_number: int
    chunk_index: int
    score: float
    content: str


class VectorStore(ABC):
    """Abstract vector database interface."""

    @abstractmethod
    def ensure_collection(self, vector_size: int) -> None:
        """Create the collection and payload indexes if they do not exist."""

    @abstractmethod
    def upsert_chunks(self, records: list[ChunkVectorRecord]) -> list[str]:
        """Upsert chunk vectors and return their point IDs."""

    @abstractmethod
    def search_chunks(
        self,
        *,
        query_embedding: list[float],
        workspace_id: uuid.UUID,
        paper_ids: list[uuid.UUID] | None = None,
        limit: int = 8,
        score_threshold: float | None = None,
    ) -> list[RetrievedVectorChunk]:
        """Search chunk vectors filtered by workspace and optional paper IDs."""

    @abstractmethod
    def delete_by_paper_id(self, paper_id: uuid.UUID) -> None:
        """Remove all vectors belonging to a paper."""


class QdrantVectorStore(VectorStore):
    """Qdrant vector store implementation for document chunk retrieval."""

    def __init__(
        self,
        *,
        url: str,
        api_key: str | None,
        collection_name: str,
        batch_size: int = 100,
    ) -> None:
        self.collection_name = collection_name
        self.batch_size = batch_size
        self._client = QdrantClient(url=url, api_key=api_key or None)

    def ensure_collection(self, vector_size: int) -> None:
        try:
            exists = self._client.collection_exists(self.collection_name)
            if not exists:
                self._client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=qdrant_models.VectorParams(
                        size=vector_size,
                        distance=qdrant_models.Distance.COSINE,
                    ),
                )
                for field_name, field_type in (
                    ("workspace_id", qdrant_models.PayloadSchemaType.KEYWORD),
                    ("paper_id", qdrant_models.PayloadSchemaType.KEYWORD),
                    ("page_number", qdrant_models.PayloadSchemaType.INTEGER),
                ):
                    self._client.create_payload_index(
                        collection_name=self.collection_name,
                        field_name=field_name,
                        field_schema=field_type,
                    )
        except Exception as exc:
            raise ExternalServiceError(
                f"Failed to prepare Qdrant collection ({type(exc).__name__})."
            ) from exc

    def upsert_chunks(self, records: list[ChunkVectorRecord]) -> list[str]:
        if not records:
            return []

        point_ids: list[str] = []
        try:
            for start in range(0, len(records), self.batch_size):
                batch = records[start : start + self.batch_size]
                points = [
                    qdrant_models.PointStruct(
                        id=str(rec.chunk_id),
                        vector=rec.embedding,
                        payload={
                            "chunk_id": str(rec.chunk_id),
                            "paper_id": str(rec.paper_id),
                            "workspace_id": str(rec.workspace_id),
                            "page_number": rec.page_number,
                            "chunk_index": rec.chunk_index,
                            "content": rec.content,
                        },
                    )
                    for rec in batch
                ]
                self._client.upsert(
                    collection_name=self.collection_name,
                    points=points,
                    wait=True,
                )
                point_ids.extend(str(rec.chunk_id) for rec in batch)
        except Exception as exc:
            raise ExternalServiceError(
                f"Failed to upsert vectors to Qdrant ({type(exc).__name__})."
            ) from exc

        return point_ids

    def search_chunks(
        self,
        *,
        query_embedding: list[float],
        workspace_id: uuid.UUID,
        paper_ids: list[uuid.UUID] | None = None,
        limit: int = 8,
        score_threshold: float | None = None,
    ) -> list[RetrievedVectorChunk]:
        try:
            if not self._client.collection_exists(self.collection_name):
                return []

            must_conditions: list[qdrant_models.Condition] = [
                qdrant_models.FieldCondition(
                    key="workspace_id",
                    match=qdrant_models.MatchValue(value=str(workspace_id)),
                )
            ]
            if paper_ids:
                must_conditions.append(
                    qdrant_models.FieldCondition(
                        key="paper_id",
                        match=qdrant_models.MatchAny(
                            any=[str(pid) for pid in paper_ids]
                        ),
                    )
                )

            response = self._client.query_points(
                collection_name=self.collection_name,
                query=query_embedding,
                query_filter=qdrant_models.Filter(must=must_conditions),
                limit=limit,
                score_threshold=score_threshold,
                with_payload=True,
            )
        except Exception as exc:
            raise ExternalServiceError(
                f"Failed to query Qdrant vectors ({type(exc).__name__})."
            ) from exc

        hits: list[RetrievedVectorChunk] = []
        for point in response.points:
            payload = point.payload or {}
            try:
                chunk_id = uuid.UUID(str(payload.get("chunk_id") or point.id))
                paper_id = uuid.UUID(str(payload["paper_id"]))
                hit_workspace_id = uuid.UUID(str(payload["workspace_id"]))
                page_number = int(payload["page_number"])
                chunk_index = int(payload.get("chunk_index", 0))
            except (KeyError, ValueError, TypeError):
                continue

            hits.append(
                RetrievedVectorChunk(
                    chunk_id=chunk_id,
                    paper_id=paper_id,
                    workspace_id=hit_workspace_id,
                    page_number=page_number,
                    chunk_index=chunk_index,
                    score=float(point.score),
                    content=str(payload.get("content") or ""),
                )
            )
        return hits

    def delete_by_paper_id(self, paper_id: uuid.UUID) -> None:
        try:
            if not self._client.collection_exists(self.collection_name):
                return
            self._client.delete(
                collection_name=self.collection_name,
                points_selector=qdrant_models.FilterSelector(
                    filter=qdrant_models.Filter(
                        must=[
                            qdrant_models.FieldCondition(
                                key="paper_id",
                                match=qdrant_models.MatchValue(value=str(paper_id)),
                            )
                        ]
                    )
                ),
                wait=True,
            )
        except UnexpectedResponse as exc:
            if exc.status_code == 404:
                return
            raise ExternalServiceError(
                f"Failed to delete vectors from Qdrant ({type(exc).__name__})."
            ) from exc
        except Exception as exc:
            raise ExternalServiceError(
                f"Failed to delete vectors from Qdrant ({type(exc).__name__})."
            ) from exc


def get_vector_store(settings: Settings | None = None) -> VectorStore:
    """Instantiate the configured Qdrant vector store."""
    resolved = settings or get_settings()
    if not resolved.QDRANT_URL:
        raise ConfigurationError(
            "QDRANT_URL must be configured to store and search document vectors."
        )
    return QdrantVectorStore(
        url=resolved.QDRANT_URL,
        api_key=resolved.QDRANT_API_KEY,
        collection_name=resolved.QDRANT_COLLECTION_NAME,
    )
