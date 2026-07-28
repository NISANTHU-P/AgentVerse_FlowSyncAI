"""
agents/execution/__init__.py

Importing each agent module triggers @registry.register() at import time.
"""

from app.agents.execution.progress_monitoring_agent import ProgressMonitoringAgent
from app.agents.execution.calendar_integration_agent import CalendarIntegrationAgent
from app.agents.execution.notification_reminder_agent import NotificationReminderAgent
from app.agents.execution.documentation_agent import DocumentationAgent

__all__ = [
    "ProgressMonitoringAgent",
    "CalendarIntegrationAgent",
    "NotificationReminderAgent",
    "DocumentationAgent",
]
