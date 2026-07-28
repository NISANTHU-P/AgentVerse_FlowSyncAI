"""
intelligence/schemas.py

Pydantic output models specific to intelligence agents.
Only models that do not already exist in agents/shared/schemas.py are defined here.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── RiskPredictionAgent ───────────────────────────────────────────────────────

class RiskItem(BaseModel):
    risk_title: str
    description: str
    category: str          # schedule | resource | dependency | scope | technical | external
    probability: str       # high | medium | low
    impact: str            # critical | high | medium | low
    risk_score: int        # 1-10
    affected_tasks: list[str] = Field(default_factory=list)
    mitigation: str = ""
    early_warning_signs: list[str] = Field(default_factory=list)


class RiskPredictionResult(BaseModel):
    risks: list[RiskItem] = Field(default_factory=list)
    overall_risk_level: str = "medium"   # low | medium | high | critical
    deadline_at_risk: bool = False
    schedule_at_risk: bool = False
    confidence_score: float = 0.8
    recommendations: list[str] = Field(default_factory=list)


# ── ProductivityPredictionAgent ───────────────────────────────────────────────

class ProductivityPrediction(BaseModel):
    predicted_daily_hours: float = 0.0
    predicted_weekly_hours: float = 0.0
    completion_probability: float = 0.0   # 0.0-1.0
    burnout_probability: float = 0.0      # 0.0-1.0
    confidence: float = 0.8
    trend: str = "steady"                 # improving | steady | declining
    recommendations: list[str] = Field(default_factory=list)
    reasoning: str = ""


# ── ProductivityScoringAgent ──────────────────────────────────────────────────

class ProductivityScore(BaseModel):
    focus_score: float = 0.0             # 0-100
    completion_score: float = 0.0        # 0-100
    consistency_score: float = 0.0       # 0-100
    schedule_adherence_score: float = 0.0  # 0-100
    overall_score: float = 0.0           # 0-100
    grade: str = "C"                     # A | B | C | D | F
    improvement_suggestions: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)


# ── BottleneckDetectionAgent ──────────────────────────────────────────────────

class Bottleneck(BaseModel):
    title: str
    severity: str          # critical | high | medium | low
    category: str          # dependency | resource | calendar | scope | process
    root_cause: str
    affected_tasks: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    estimated_delay_days: float = 0.0


class BottleneckDetectionResult(BaseModel):
    bottlenecks: list[Bottleneck] = Field(default_factory=list)
    critical_count: int = 0
    total_estimated_delay_days: float = 0.0
    immediate_actions: list[str] = Field(default_factory=list)


# ── TimeEstimationAgent ───────────────────────────────────────────────────────

class TaskTimeEstimate(BaseModel):
    task_title: str
    remaining_hours: float
    estimated_completion_date: str
    confidence: float = 0.8
    notes: str = ""


class TimeEstimationResult(BaseModel):
    task_estimates: list[TaskTimeEstimate] = Field(default_factory=list)
    total_remaining_hours: float = 0.0
    goal_completion_date: str = ""
    project_completion_date: str = ""
    confidence: float = 0.8
    assumptions: list[str] = Field(default_factory=list)
