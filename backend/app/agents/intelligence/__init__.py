"""
agents/intelligence/__init__.py

Importing each agent module triggers @registry.register() at import time.
"""

from app.agents.intelligence.risk_prediction_agent import RiskPredictionAgent
from app.agents.intelligence.productivity_prediction_agent import ProductivityPredictionAgent
from app.agents.intelligence.productivity_scoring_agent import ProductivityScoringAgent
from app.agents.intelligence.bottleneck_detection_agent import BottleneckDetectionAgent
from app.agents.intelligence.time_estimation_agent import TimeEstimationAgent
from app.agents.intelligence.habit_behavior_agent import HabitBehaviorAgent

__all__ = [
    "RiskPredictionAgent",
    "ProductivityPredictionAgent",
    "ProductivityScoringAgent",
    "BottleneckDetectionAgent",
    "TimeEstimationAgent",
    "HabitBehaviorAgent",
]
