import json
from .core_agents import (
    goal_agent, task_agent, dependency_agent,
    priority_agent, time_estimation_agent,
    risk_prediction_agent, scheduler_agent,
    calendar_agent, focus_agent, distraction_agent,
    context_recovery_agent, meeting_agent, email_agent,
    research_agent, collaboration_agent, progress_agent,
    wellness_agent, documentation_agent
)
from .negotiation import run_negotiation

async def process_user_request(user_input: str):
    # Helper to yield formatted messages for the WebSocket
    def yield_event(agent_name: str, status: str, data: dict = None):
        return json.dumps({
            "type": "agent_event",
            "agent": agent_name,
            "status": status,
            "data": data
        })

    # 1. Goal Understanding & Context
    yield yield_event("Goal Understanding Agent", "Analyzing user input...")
    goal_data = await goal_agent.execute(f"Extract goal details from: '{user_input}'")
    yield yield_event("Goal Understanding Agent", "Completed", goal_data)

    yield yield_event("Email & Communication Agent", "Scanning simulated comms...")
    email_data = await email_agent.execute("Check for tasks.", context=goal_data)
    yield yield_event("Email & Communication Agent", "Completed", email_data)
    
    yield yield_event("Context Recovery Agent", "Restoring previous session context...")
    context_data = await context_recovery_agent.execute("Restore context.", context=goal_data)
    yield yield_event("Context Recovery Agent", "Completed", context_data)

    # 2. Task Decomposition
    yield yield_event("Task Decomposition Agent", "Breaking down goals...")
    task_data = await task_agent.execute("Decompose the goal into tasks.", context=goal_data)
    yield yield_event("Task Decomposition Agent", "Completed", task_data)

    yield yield_event("Meeting Intelligence Agent", "Drafting meeting agendas...")
    meeting_data = await meeting_agent.execute("Draft agendas.", context=goal_data)
    yield yield_event("Meeting Intelligence Agent", "Completed", meeting_data)

    # 3. Dependencies, Time Estimation & Research
    yield yield_event("Dependency Agent", "Analyzing dependencies...")
    dep_data = await dependency_agent.execute("Find dependencies.", context=task_data)
    yield yield_event("Dependency Agent", "Completed", dep_data)

    yield yield_event("Time Estimation Agent", "Estimating durations...")
    time_data = await time_estimation_agent.execute("Estimate task durations.", context=task_data)
    yield yield_event("Time Estimation Agent", "Completed", time_data)

    yield yield_event("Research Agent", "Finding resources...")
    research_data = await research_agent.execute("Find resources.", context=task_data)
    yield yield_event("Research Agent", "Completed", research_data)
    
    yield yield_event("Collaboration Agent", "Identifying team blocks...")
    collab_data = await collaboration_agent.execute("Find collaboration needs.", context=task_data)
    yield yield_event("Collaboration Agent", "Completed", collab_data)

    # 4. Priorities, Risks & Progress
    yield yield_event("Calendar Synchronization Agent", "Checking calendar for conflicts...")
    calendar_data = await calendar_agent.execute("Check calendar.", context=goal_data)
    yield yield_event("Calendar Synchronization Agent", "Completed", calendar_data)

    yield yield_event("Priority Agent", "Ranking tasks...")
    priority_data = await priority_agent.execute("Rank priorities.", context={"tasks": task_data, "deps": dep_data})
    yield yield_event("Priority Agent", "Completed", priority_data)

    yield yield_event("Progress Monitoring Agent", "Simulating burn-down analysis...")
    progress_data = await progress_agent.execute("Analyze progress.", context=time_data)
    yield yield_event("Progress Monitoring Agent", "Completed", progress_data)

    yield yield_event("Risk Prediction Agent", "Evaluating risks...")
    risk_data = await risk_prediction_agent.execute(
        "Predict risks.", 
        context={"goal": goal_data, "tasks": task_data, "times": time_data}
    )
    yield yield_event("Risk Prediction Agent", "Completed", risk_data)

    # 5. Negotiation Layer
    yield yield_event("Negotiation Engine", "Starting inter-agent negotiation...")
    negotiation_data = await run_negotiation(priority_data, risk_data, time_data)
    yield yield_event("Negotiation Engine", "Completed", negotiation_data)

    # 6. Smart Scheduling & Focus Management
    yield yield_event("Distraction Detection Agent", "Checking for distractions...")
    distraction_data = await distraction_agent.execute("Check distractions.")
    yield yield_event("Distraction Detection Agent", "Completed", distraction_data)
    
    yield yield_event("Focus Session Agent", "Injecting deep work sessions...")
    focus_data = await focus_agent.execute("Create focus blocks.", context=task_data)
    yield yield_event("Focus Session Agent", "Completed", focus_data)

    yield yield_event("Motivation & Wellness Agent", "Injecting wellness breaks...")
    wellness_data = await wellness_agent.execute("Suggest breaks.", context=time_data)
    yield yield_event("Motivation & Wellness Agent", "Completed", wellness_data)

    yield yield_event("Smart Scheduler Agent", "Finalizing schedule...")
    schedule_data = await scheduler_agent.execute(
        "Create final schedule based on resolutions.", 
        context={"tasks": task_data, "negotiation": negotiation_data, "times": time_data, "focus": focus_data}
    )
    yield yield_event("Smart Scheduler Agent", "Completed", schedule_data)

    # 7. Documentation
    yield yield_event("Documentation Agent", "Generating summary report...")
    doc_data = await documentation_agent.execute("Summarize execution.", context=schedule_data)
    yield yield_event("Documentation Agent", "Completed", doc_data)
    
    # 8. Final Response
    yield json.dumps({
        "type": "final_schedule",
        "schedule": schedule_data.get("schedule", [])
    })
