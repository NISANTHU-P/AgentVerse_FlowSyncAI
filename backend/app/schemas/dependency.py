"""
schemas/dependency.py

Pydantic v2 schemas for TaskDependency request/response contracts.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class DependencyCreate(BaseModel):
    task_id: str = Field(..., min_length=36, max_length=36)
    depends_on_task_id: str = Field(..., min_length=36, max_length=36)

    @model_validator(mode="after")
    def no_self_dependency(self) -> DependencyCreate:
        if self.task_id == self.depends_on_task_id:
            raise ValueError("A task cannot depend on itself.")
        return self


class DependencyResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    task_id: str
    depends_on_task_id: str


class DependencyGraphResponse(BaseModel):
    """Full dependency graph for a single task."""
    task_id: str
    dependencies: list[DependencyResponse]   # tasks this task depends on
    dependents: list[DependencyResponse]      # tasks that depend on this task
