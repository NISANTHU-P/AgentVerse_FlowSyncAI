"""
vector_store.py

Abstract interface for the vector store backend.

This is a pure interface — no ChromaDB, no embedding model, no implementation.
The concrete ChromaDB implementation will be added in a future phase.

All agents and memory managers depend on this interface, not the implementation,
following the Dependency Inversion Principle.

Implementations must:
  - Be async throughout
  - Handle their own connection lifecycle
  - Raise VectorStoreException on unrecoverable errors
  - Be thread-safe
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.ai.memory.memory_models import VectorDocument, SearchResult
from app.core.logging import get_logger

logger = get_logger(__name__)


class VectorStoreException(Exception):
    """Raised when a vector store operation fails."""
    pass


class BaseVectorStore(ABC):
    """
    Abstract vector store interface.

    Concrete implementations (ChromaDB, Pinecone, pgvector, etc.)
    inherit from this class and implement all abstract methods.
    """

    # ── Write Operations ──────────────────────────────────────────────────────

    @abstractmethod
    async def store(
        self,
        document: VectorDocument,
        collection: str | None = None,
    ) -> str:
        """
        Persist a document and its embedding.

        Args:
            document:   VectorDocument to store (embedding may be None — implementation generates it)
            collection: Override the document's collection field

        Returns:
            The document ID as stored.
        """
        ...

    @abstractmethod
    async def store_batch(
        self,
        documents: list[VectorDocument],
        collection: str | None = None,
    ) -> list[str]:
        """Persist multiple documents in a single batch operation."""
        ...

    # ── Read Operations ───────────────────────────────────────────────────────

    @abstractmethod
    async def retrieve(
        self,
        document_id: str,
        collection: str | None = None,
    ) -> VectorDocument | None:
        """
        Retrieve a document by its ID.

        Returns:
            VectorDocument if found, None otherwise.
        """
        ...

    @abstractmethod
    async def search(
        self,
        query: str,
        top_k: int = 5,
        collection: str | None = None,
        filters: dict | None = None,
    ) -> list[SearchResult]:
        """
        Semantic similarity search.

        Args:
            query:      Natural language query string
            top_k:      Maximum number of results to return
            collection: Restrict search to this collection
            filters:    Metadata filters (implementation-specific format)

        Returns:
            List of SearchResult ordered by descending similarity score.
        """
        ...

    # ── Delete Operations ─────────────────────────────────────────────────────

    @abstractmethod
    async def delete(
        self,
        document_id: str,
        collection: str | None = None,
    ) -> bool:
        """
        Delete a document by ID.

        Returns:
            True if deleted, False if not found.
        """
        ...

    @abstractmethod
    async def clear(
        self,
        collection: str | None = None,
    ) -> int:
        """
        Delete all documents in a collection.

        Returns:
            Number of documents deleted.
        """
        ...

    # ── Utility ───────────────────────────────────────────────────────────────

    @abstractmethod
    async def count(self, collection: str | None = None) -> int:
        """Return the number of documents in a collection."""
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the vector store is reachable and operational."""
        ...


class NullVectorStore(BaseVectorStore):
    """
    No-op implementation used when no vector store is configured.

    Logs warnings and returns empty results. Allows the system to run
    without a vector store — agents degrade gracefully.
    """

    async def store(self, document: VectorDocument, collection: str | None = None) -> str:
        logger.warning("NullVectorStore: store() called — no vector store configured.")
        return document.id

    async def store_batch(self, documents: list[VectorDocument], collection: str | None = None) -> list[str]:
        logger.warning("NullVectorStore: store_batch() called — no vector store configured.")
        return [d.id for d in documents]

    async def retrieve(self, document_id: str, collection: str | None = None) -> VectorDocument | None:
        logger.warning("NullVectorStore: retrieve() called — no vector store configured.")
        return None

    async def search(self, query: str, top_k: int = 5, collection: str | None = None, filters: dict | None = None) -> list[SearchResult]:
        logger.warning("NullVectorStore: search() called — no vector store configured.")
        return []

    async def delete(self, document_id: str, collection: str | None = None) -> bool:
        logger.warning("NullVectorStore: delete() called — no vector store configured.")
        return False

    async def clear(self, collection: str | None = None) -> int:
        logger.warning("NullVectorStore: clear() called — no vector store configured.")
        return 0

    async def count(self, collection: str | None = None) -> int:
        return 0

    async def health_check(self) -> bool:
        return True
