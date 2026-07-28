"""
communication/schemas.py

Pydantic output models for communication agents.
Only models not already present in shared/schemas.py or intelligence/schemas.py.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── TeamCollaborationAgent ────────────────────────────────────────────────────

class BlockerItem(BaseModel):
    title: str
    description: str
    affected_tasks: list[str] = Field(default_factory=list)
    suggested_resolution: str = ""


class CollaborationUpdate(BaseModel):
    project_title: str
    status_summary: str
    progress_percentage: float = 0.0
    blockers: list[BlockerItem] = Field(default_factory=list)
    collaboration_suggestions: list[str] = Field(default_factory=list)
    update_text: str = ""


# ── CommunicationAgent ────────────────────────────────────────────────────────

class CommunicationOutput(BaseModel):
    output_type: str   # email | slack | teams | summary | rewrite
    subject: str = ""  # for email
    body: str
    tone: str = "professional"  # professional | casual | formal | concise
    channel: str = ""  # slack_channel or teams_channel if applicable
    word_count: int = 0
