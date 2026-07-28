"""
documentation_tool.py

Tool interface for storing and retrieving AI-generated documentation.

Agents use this to persist summaries, reports, and structured notes
to the vector store for future retrieval.
No business logic — delegates to MemoryManager and VectorStore.
"""

from __future__ import annotations

from pydantic import Field

from app.ai.tools.base_tool import BaseTool, ToolInput, ToolResult
from app.ai.memory.vector_store import BaseVectorStore, NullVectorStore
from app.ai.memory.memory_models import VectorDocument
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Input Models ──────────────────────────────────────────────────────────────

class StoreDocumentInput(ToolInput):
    content: str = Field(..., min_length=1)
    doc_type: str = Field(default="note", description="e.g., summary, report, reflection")
    tags: list[str] = Field(default_factory=list)
    project_id: str | None = Field(default=None)
    task_id: str | None = Field(default=None)


class SearchDocumentsInput(ToolInput):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    doc_type: str | None = Field(default=None)


class RetrieveDocumentInput(ToolInput):
    document_id: str = Field(...)


class DeleteDocumentInput(ToolInput):
    document_id: str = Field(...)


# ── Tool Implementations ──────────────────────────────────────────────────────

class StoreDocumentTool(BaseTool):
    name = "documentation.store"
    description = "Store an AI-generated document, summary, or note in long-term memory."
    category = "documentation"
    is_read_only = False
    required_permissions = ["documentation:write"]

    def __init__(self, vector_store: BaseVectorStore | None = None) -> None:
        self._vector_store = vector_store or NullVectorStore()

    async def execute(self, input_data: ToolInput) -> ToolResult:
        data = StoreDocumentInput.model_validate(input_data.model_dump())

        doc = VectorDocument(
            content=data.content,
            metadata={
                "user_id": data.user_id,
                "doc_type": data.doc_type,
                "tags": data.tags,
                "project_id": data.project_id,
                "task_id": data.task_id,
            },
        )
        doc_id = await self._vector_store.store(doc)
        return ToolResult.ok(data={"document_id": doc_id})


class SearchDocumentsTool(BaseTool):
    name = "documentation.search"
    description = "Semantic search over stored documents and notes."
    category = "documentation"
    is_read_only = True

    def __init__(self, vector_store: BaseVectorStore | None = None) -> None:
        self._vector_store = vector_store or NullVectorStore()

    async def execute(self, input_data: ToolInput) -> ToolResult:
        data = SearchDocumentsInput.model_validate(input_data.model_dump())

        filters = {"user_id": data.user_id}
        if data.doc_type:
            filters["doc_type"] = data.doc_type

        results = await self._vector_store.search(
            query=data.query,
            top_k=data.top_k,
            filters=filters,
        )
        return ToolResult.ok(
            data=[
                {
                    "id": r.document.id,
                    "content": r.document.content,
                    "score": r.score,
                    "metadata": r.document.metadata,
                }
                for r in results
            ]
        )


class RetrieveDocumentTool(BaseTool):
    name = "documentation.retrieve"
    description = "Retrieve a specific document by its ID."
    category = "documentation"
    is_read_only = True

    def __init__(self, vector_store: BaseVectorStore | None = None) -> None:
        self._vector_store = vector_store or NullVectorStore()

    async def execute(self, input_data: ToolInput) -> ToolResult:
        data = RetrieveDocumentInput.model_validate(input_data.model_dump())
        doc = await self._vector_store.retrieve(data.document_id)
        if doc is None:
            return ToolResult.fail(f"Document '{data.document_id}' not found.")
        return ToolResult.ok(data={"id": doc.id, "content": doc.content, "metadata": doc.metadata})


class DeleteDocumentTool(BaseTool):
    name = "documentation.delete"
    description = "Delete a stored document by its ID."
    category = "documentation"
    is_read_only = False
    required_permissions = ["documentation:write"]

    def __init__(self, vector_store: BaseVectorStore | None = None) -> None:
        self._vector_store = vector_store or NullVectorStore()

    async def execute(self, input_data: ToolInput) -> ToolResult:
        data = DeleteDocumentInput.model_validate(input_data.model_dump())
        deleted = await self._vector_store.delete(data.document_id)
        return ToolResult.ok(data={"deleted": deleted, "document_id": data.document_id})
