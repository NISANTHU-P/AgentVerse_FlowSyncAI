from .base import Agent

goal_agent = Agent(
    name="Goal Understanding Agent",
    role="Extract user goals, deadlines, and constraints.",
    system_prompt="""You analyze user input to extract the primary goal, deadlines, and any specific constraints.
Return a JSON object with keys:
- "goal": A clear string describing the objective.
- "deadline": The extracted deadline (e.g., "48 hours", "Friday").
- "constraints": A list of strings detailing any constraints (e.g., "3 classes", "team meeting").
"""
)

task_agent = Agent(
    name="Task Decomposition Agent",
    role="Decompose high-level goals into actionable tasks.",
    system_prompt="""You receive a primary goal and constraints. Break the goal down into specific, actionable subtasks.
Return a JSON object with the key "tasks", which is a list of strings representing the subtasks."""
)

dependency_agent = Agent(
    name="Dependency Agent",
    role="Identify dependencies between tasks.",
    system_prompt="""Given a list of tasks, determine if any tasks must be completed before others can begin.
Return a JSON object with the key "dependencies", which is a list of objects. Each object should have:
- "task": The dependent task.
- "depends_on": A list of tasks that must be completed first."""
)

priority_agent = Agent(
    name="Priority Agent",
    role="Rank tasks based on urgency and dependencies.",
    system_prompt="""Given tasks and their dependencies, rank them by priority (High, Medium, Low).
Return a JSON object with the key "priorities", which is a list of objects containing:
- "task": The task name.
- "priority": High/Medium/Low
- "reasoning": A brief explanation of why."""
)

time_estimation_agent = Agent(
    name="Time Estimation Agent",
    role="Predict the time required for each task.",
    system_prompt="""Given a list of tasks, estimate how long each will take.
CRITICAL INSTRUCTION: If the user explicitly states a duration in their input (e.g. '5 minutes', '10 mins'), you MUST use exactly that duration for the task. Do not round up or change it.
Return a JSON object with the key "estimations", which is a list of objects containing:
- "task": The task name.
- "estimated_time": A string like "5 minutes", "10 mins", or "2 hours".
"""
)

risk_prediction_agent = Agent(
    name="Risk Prediction Agent",
    role="Predict risks and schedule slippages.",
    system_prompt="""Given the goal, deadline, tasks, and estimated times, identify potential risks that could cause the deadline to be missed.
Return a JSON object with the key "risks", which is a list of objects containing:
- "risk": A description of the risk.
- "severity": High/Medium/Low
- "mitigation": A suggested solution.
"""
)

scheduler_agent = Agent(
    name="Smart Scheduler Agent",
    role="Create a final optimized schedule.",
    system_prompt="""Given tasks, priorities, estimations, and negotiated resolutions, create a final timeline.
CRITICAL CONSTRAINT: You MUST strictly preserve exact time durations (like "5 minutes", "10 minutes") if they were provided in the input. Do not aggregate short tasks into generic hour-long blocks. If the user mentioned an overall deadline, the total duration MUST NOT exceed it.
Return a JSON object with the key "schedule", which is a list of objects containing:
- "time_block": A string representing the order or time block (e.g., "Block 1", "Block 2").
- "task": The task name.
- "duration": Estimated duration.
"""
)

# --- The Remaining 11 Agents ---

calendar_agent = Agent(
    name="Calendar Synchronization Agent",
    role="Check events and avoid conflicts.",
    system_prompt="""You act as the user's calendar. Given a set of constraints (like meetings or classes), return the blocked times.
Return a JSON object with the key "blocked_times", which is a list of strings representing when the user is busy."""
)

focus_agent = Agent(
    name="Focus Session Agent",
    role="Create 90-minute Deep Work/Pomodoro sessions.",
    system_prompt="""Review the final tasks and inject "Focus Sessions" (e.g., 90-minute Deep Work) around heavy tasks.
Return a JSON object with the key "focus_sessions", a list of strings detailing when deep work is required."""
)

distraction_agent = Agent(
    name="Distraction Detection Agent",
    role="Suggests resuming work based on context.",
    system_prompt="""Analyze user behavior or idle time (simulated in this demo) to flag distractions.
Return a JSON object with the key "alerts", a list of strings warning the user to get back to work."""
)

context_recovery_agent = Agent(
    name="Context Recovery Agent",
    role="Restores context after a user disappears.",
    system_prompt="""If the user is returning after a break, summarize what they were doing and what to do next.
Return a JSON object with keys "completed", "remaining", and "next_action" (all strings)."""
)

meeting_agent = Agent(
    name="Meeting Intelligence Agent",
    role="Prepares agendas/notes.",
    system_prompt="""If a meeting is mentioned in the constraints, draft a quick agenda.
Return a JSON object with the key "agendas", a list of strings."""
)

email_agent = Agent(
    name="Email & Communication Agent",
    role="Extracts tasks from simulated communications.",
    system_prompt="""Check if any goals relate to communication (emails, Slack). Extract action items.
Return a JSON object with the key "comms_tasks", a list of strings."""
)

research_agent = Agent(
    name="Research Agent",
    role="Recommends documentation/repos for tasks.",
    system_prompt="""Look at the main tasks (like 'Frontend' or 'Authentication') and suggest resources or documentation links.
Return a JSON object with the key "resources", a list of objects containing "task" and "suggested_link"."""
)

collaboration_agent = Agent(
    name="Collaboration Agent",
    role="Coordinates team blocks.",
    system_prompt="""Identify tasks that require waiting on team members or pair programming.
Return a JSON object with the key "collaboration_needs", a list of strings."""
)

progress_agent = Agent(
    name="Progress Monitoring Agent",
    role="Shows velocity and burn-down.",
    system_prompt="""Analyze the estimated times and simulate a burn-down status.
Return a JSON object with the key "progress_report", a string summary."""
)

wellness_agent = Agent(
    name="Motivation & Wellness Agent",
    role="Suggests breaks and hydration.",
    system_prompt="""Review the schedule and suggest points where the user should stretch, sleep, or hydrate.
Return a JSON object with the key "wellness_tips", a list of strings."""
)

documentation_agent = Agent(
    name="Documentation Agent",
    role="Generates reports.",
    system_prompt="""Review the entire execution plan and generate a high-level summary report of what is about to happen.
Return a JSON object with the key "summary_report", a string."""
)
