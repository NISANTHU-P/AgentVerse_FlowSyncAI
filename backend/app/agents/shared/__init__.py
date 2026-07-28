"""agents/shared/__init__.py"""

from app.agents.shared.schemas import (
    GoalAnalysis,
    TaskItem,
    TaskDecompositionResult,
    DependencyEdge,
    DependencyAnalysisResult,
    ScheduledBlock,
    ScheduleResult,
    PrioritizedTask,
    ResourceAllocation,
)
from app.agents.shared.prompts import (
    goal_understanding_vars,
    task_decomposition_vars,
    dependency_analysis_vars,
    scheduling_vars,
    priority_optimization_vars,
    resource_allocation_vars,
)
from app.agents.shared.utils import (
    safe_parse_list,
    safe_parse_dict,
    extract_json_field,
    tasks_to_summary_list,
    sum_estimated_hours,
    build_memory_content,
)

__all__ = [
    # Schemas
    "GoalAnalysis", "TaskItem", "TaskDecompositionResult",
    "DependencyEdge", "DependencyAnalysisResult",
    "ScheduledBlock", "ScheduleResult",
    "PrioritizedTask", "ResourceAllocation",
    # Prompt helpers
    "goal_understanding_vars", "task_decomposition_vars",
    "dependency_analysis_vars", "scheduling_vars",
    "priority_optimization_vars", "resource_allocation_vars",
    # Utils
    "safe_parse_list", "safe_parse_dict", "extract_json_field",
    "tasks_to_summary_list", "sum_estimated_hours", "build_memory_content",
]
