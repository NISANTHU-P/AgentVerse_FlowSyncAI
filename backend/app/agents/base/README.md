# FlowSync AI — Agent Framework

## Overview

Every one of the 20 FlowSync AI agents inherits from `BaseAgent`.
This framework provides a shared lifecycle, automatic logging, timeout
enforcement, error handling, and database persistence — so each agent
only needs to implement its core logic.

---

## Folder Structure

```
agents/
  base/
    base_agent.py       ← Abstract base class (inherit this)
    agent_context.py    ← Immutable request envelope
    agent_result.py     ← Standardized response envelope
    agent_registry.py   ← Singleton agent discovery registry
    agent_memory.py     ← Abstract memory interface
    agent_types.py      ← AgentType / AgentStatus / AgentTier enums
    exceptions.py       ← Agent-specific exception hierarchy
    __init__.py         ← Public API (import from here)
  orchestrator/
    orchestrator.py     ← Master routing agent (Phase 5)
  <agent_name>/
    <agent_name>_agent.py
```

---

## How to Create a New Agent

### 1. Create the file

```
app/agents/goal_understanding/goal_understanding_agent.py
```

### 2. Inherit BaseAgent and set class attributes

```python
from app.agents.base import (
    BaseAgent, AgentType, AgentContext, AgentResult,
    AgentValidationException, AgentExecutionException, registry
)

@registry.register(AgentType.GOAL_UNDERSTANDING)
class GoalUnderstandingAgent(BaseAgent):

    agent_type  = AgentType.GOAL_UNDERSTANDING
    description = "Decomposes user intent into structured goals."
    timeout     = 45.0  # seconds

    async def validate(self, context: AgentContext) -> None:
        if not context.project_id:
            raise AgentValidationException(
                self.agent_type, "project_id is required."
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        db = self._require_db()

        # ... query DB, call LLM, build goals ...

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message="Identified 3 goals for the project.",
            data={"goals": [...]},
            next_agents=[AgentType.TASK_DECOMPOSITION],
        )
```

### 3. Register the agent

The `@registry.register(AgentType.X)` decorator handles registration
automatically when the module is imported.

Import the agent module in `app/agents/__init__.py` to ensure it is
loaded at startup.

---

## Agent Lifecycle

```
run(context)
  │
  ├── initialize()      One-time setup (LLM client, config)
  │
  ├── validate()        Check context has required fields
  │                     → raises AgentValidationException if invalid
  │
  ├── execute()         ← YOU IMPLEMENT THIS
  │   (with timeout)    → raises AgentExecutionException on failure
  │
  ├── post_process()    Enrich result, write to DB, push notifications
  │
  └── cleanup()         Release resources (always runs)
        │
        └── _persist_log()   Writes AgentLog row automatically
```

---

## AgentContext — What Gets Passed In

```python
context = AgentContext(
    user_id="uuid",
    project_id="uuid",   # optional
    goal_id="uuid",      # optional, requires project_id
    task_id="uuid",      # optional, requires goal_id
    metadata={"extra": "data"},
)
```

Context is **frozen** — agents cannot mutate it.
Use `context.with_metadata(key=value)` to create an enriched copy.

---

## AgentResult — What Every Agent Returns

```python
# Success
AgentResult.success_result(
    agent_name=self.agent_type,
    message="Done.",
    data={"key": "value"},
    next_agents=[AgentType.PRIORITY],
    warnings=["Some data was missing, used defaults."],
)

# Failure
AgentResult.failure_result(
    agent_name=self.agent_type,
    message="LLM call failed.",
    errors=["HTTP 503 from Gemini API"],
)
```

---

## Agent Tiers (Execution Order)

| Tier | Agents |
|------|--------|
| 0 — Orchestration | Orchestrator |
| 1 — Planning | Goal Understanding, Task Decomposition, Dependency, Priority |
| 2 — Scheduling | Time Estimation, Smart Scheduler, Calendar Integration |
| 3 — Execution | Focus Management, Context Recovery, Notification & Reminder |
| 4 — Intelligence | Research Assistant, Progress Monitoring, Risk Prediction, Productivity Analytics |
| 5 — Learning | Habit & Behavior, Team Collaboration, Communication |
| 6 — Reporting | Documentation, Reflection & Recommendation |

---

## Memory Interface

Agents that need semantic memory use `self.memory`:

```python
from app.agents.base import MemoryEntry

entry = MemoryEntry(
    id=generate_uuid(),
    agent_name=self.name,
    user_id=context.user_id,
    content="User prefers morning focus blocks.",
    metadata={"project_id": context.project_id},
)
await self.memory.save(entry)

results = await self.memory.search(
    query="user scheduling preferences",
    user_id=context.user_id,
    top_k=3,
)
```

The backend (ChromaDB) is injected — agents never import ChromaDB directly.

---

## Coding Standards

- Every agent file has exactly one class
- Class name matches file name in PascalCase
- `agent_type`, `description`, `timeout` are always set as class attributes
- `validate()` raises `AgentValidationException` — never returns False
- `execute()` raises `AgentExecutionException` — never returns None
- Use `self._warn(msg)` for non-fatal issues, never `print()`
- Use `self._require_db()` and `self._require_memory()` for safe injection access
- `next_agents` in the result drives Orchestrator routing — always populate it
