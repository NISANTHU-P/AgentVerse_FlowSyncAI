from .base import Agent
import json

negotiator_agent = Agent(
    name="Negotiation Engine",
    role="Simulate negotiation between Priority, Risk, and Scheduler agents.",
    system_prompt="""You act as the arbiter of a negotiation between different specialized agents.
Given the Priorities, Risks, and Estimations for a set of tasks, you simulate a short debate.
The Priority Agent wants the most urgent tasks done first.
The Risk Agent warns about dependencies and deadlines.
The Scheduler Agent tries to find a balanced compromise.

Return a JSON object containing:
- "debate_log": A list of strings, each representing a statement from an agent (e.g., "Priority Agent: ...", "Risk Agent: ...", "Scheduler Agent: ...").
- "resolution": A string summarizing the agreed-upon strategy.
"""
)

async def run_negotiation(priorities, risks, estimations):
    context = {
        "priorities": priorities,
        "risks": risks,
        "estimations": estimations
    }
    
    result = await negotiator_agent.execute(
        "Conduct a negotiation to resolve any scheduling conflicts and mitigate risks based on the provided context.",
        context=context
    )
    return result
