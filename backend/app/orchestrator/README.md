# Intelligent Orchestrator

The FlowSync Orchestrator is the central brain that coordinates all AI agent execution. It dynamically selects, plans, dispatches, and recovers agents based on user intent — without requiring a pre-defined workflow graph.

---

## Folder Structure

```
app/orchestrator/
├── __init__.py                    # Package public API
├── orchestrator.py                # Central coordinator — primary entry point
├── agent_selector.py              # Agent selection (static/rule/LLM/priority)
├── workflow_planner.py            # Execution plan builder (sequential + parallel)
├── execution_manager.py           # Per-run execution state tracker
├── agent_dispatcher.py            # Agent instantiation and async dispatch
├── retry_manager.py               # Retry policy with exponential backoff
├── failure_handler.py             # Failure classification and recovery actions
├── decision_engine.py             # Routing, fallback strategy, dynamic re-planning
├── context_manager.py             # Shared WorkflowContext management
├── orchestrator_events.py         # Immutable event objects (observability)
├── orchestrator_exceptions.py     # Exception hierarchy
└── README.md
```

---

## Decision-Making Architecture

```
OrchestrationRequest
        │
        ▼
  AgentSelector ──────────────────────────────────────────────────────────────
  (4 strategies in priority order)                                            │
    1. STATIC   — explicit agent list from caller                             │
    2. RULE     — intent keyword → agent map                                  │
    3. LLM      — LLM picks from registered agents                            │
    4. PRIORITY — all registered agents, tier-ordered                         │
        │                                                                     │
        ▼                                                                     │
  DecisionEngine                                                              │
    - Classifies agents as critical / optional                                │
    - Selects FallbackStrategy                                                │
    - Builds ExecutionPlan via WorkflowPlanner                                │
        │                                                                     │
        ▼                                                                     │
  ExecutionPlan                                                               │
    - Sequential steps (one agent per step)                                   │
    - Parallel steps (same-tier agents run concurrently)                      │
        │                                                                     │
        ▼                                                                     │
  AgentDispatcher ──► BaseAgent.run() ──► AgentResult                        │
        │                                      │                              │
        │                              success │ failure                      │
        │                                  │   │                              │
        │                                  │   ▼                              │
        │                                  │  FailureHandler.analyse()        │
        │                                  │   │                              │
        │                                  │   ▼                              │
        │                                  │  RecoveryAction                  │
        │                                  │   RETRY → RetryManager.wait()   │
        │                                  │   SKIP  → continue               │
        │                                  │   DEGRADE → continue             │
        │                                  │   ABORT → stop pipeline          │
        │                                  │                                  │
        ▼                                  ▼                                  │
  OrchestratorContextManager.merge_agent_result()                            │
        │                                                                     │
        ▼                                                                     │
  OrchestrationResult ◄───────────────────────────────────────────────────────
```

---

## Agent Selection Strategy

| Strategy | When Used | How |
|---|---|---|
| STATIC | Caller provides `explicit_agents` | Pass-through, filter unregistered |
| RULE | Intent matches `_INTENT_AGENT_MAP` | Keyword lookup + context filter |
| LLM | `use_llm_routing=True` + LLMService available | LLM picks from registered agents |
| PRIORITY | No other strategy matches | All registered agents, tier-ordered |

Context filtering is applied after rule selection: agents requiring `project_id` or `goal_id` are automatically skipped if those values are absent from the context.

---

## Execution Lifecycle

```
1. Validate request (user_id, intent required)
2. Build orchestration_id (UUID)
3. Inject AI infrastructure (LLMService, MemoryManager, ToolRegistry)
4. Select agents → SelectionResult
5. Build decision → OrchestrationDecision (plan + fallback strategy)
6. For each PlanStep:
   a. Sequential: execute agents one by one
   b. Parallel: asyncio.gather() all agents in the step
7. For each agent:
   a. Dispatch → AgentResult
   b. On success: merge output into WorkflowContext
   c. On failure: classify → retry / skip / degrade / abort
8. Dynamic re-planning: if agent.result.next_agents is non-empty,
   insert those agents into the remaining plan
9. Build OrchestrationResult from ExecutionManager + ContextManager
```

---

## Failure Recovery

| FailureCategory | Default RecoveryAction | Notes |
|---|---|---|
| TRANSIENT | RETRY | LLM errors, timeouts, rate limits |
| TOOL | RETRY | Tool execution failures |
| VALIDATION | SKIP | Bad input — retrying won't help |
| CONTEXT | SKIP | Missing required context |
| UNEXPECTED | DEGRADE | Unknown errors — conservative |

The `DecisionEngine.decide_on_failure()` overrides these defaults:
- Critical agents (PLANNING tier) → ABORT on non-retryable failures
- Optional agents (INTELLIGENCE/LEARNING/REPORTING) → DEGRADE instead of ABORT

Retry policy (default):
- Max 3 attempts
- Base delay: 1.0s
- Backoff multiplier: 2.0x
- Max delay: 30s

---

## Context Propagation

`OrchestratorContextManager` wraps the `WorkflowContext` and:
1. Builds a scoped `AgentContext` for each agent invocation via `build_agent_context()`
2. Merges each agent's `result.data` back into `WorkflowContext.agent_outputs` after completion
3. Accumulates LLM usage statistics from `result.metadata["token_usage"]`
4. Maintains a scratch space for orchestrator-level intermediate values
5. Logs every mutation with a timestamp for full auditability

---

## Integration with the Workflow Engine

The Orchestrator and WorkflowEngine serve complementary roles:

| | Orchestrator | WorkflowEngine |
|---|---|---|
| Use case | Ad-hoc, intent-driven requests | Pre-defined structured workflows |
| Agent selection | Dynamic (4 strategies) | Fixed (graph nodes) |
| Graph | None — direct dispatch | LangGraph StateGraph |
| Checkpointing | None | Full checkpoint/recovery |
| Entry point | `orchestrator.run(request)` | `engine.run(workflow_name, context)` |

The Orchestrator can delegate to the WorkflowEngine via `orchestrator.run_workflow()` for structured pipelines that benefit from LangGraph's graph execution and checkpointing.

---

## How Future Agents Plug In

Adding a new agent requires exactly three steps:

```python
# 1. Create the agent class
from app.agents.base.base_agent import BaseAgent
from app.agents.base.agent_types import AgentType

class MyNewAgent(BaseAgent):
    agent_type = AgentType.MY_NEW_AGENT
    description = "Does something useful."

    async def execute(self, context: AgentContext) -> AgentResult:
        ...
        return AgentResult.success_result(self.agent_type, "Done.", data={...})

# 2. Register it
from app.agents.base.agent_registry import registry
registry.register_agent(AgentType.MY_NEW_AGENT, MyNewAgent)

# 3. Add it to the intent map (optional — for rule-based selection)
# In agent_selector.py:
_INTENT_AGENT_MAP["my_intent"] = [..., AgentType.MY_NEW_AGENT]
```

The Orchestrator will automatically discover, instantiate, inject dependencies,
dispatch, retry on failure, and merge the output — with zero changes to the
Orchestrator itself.

---

## Future Improvements

| Improvement | Description |
|---|---|
| Event bus | Forward `OrchestratorEvent` to WebSocket / Kafka for live UI updates |
| Orchestration history | Persist `OrchestrationResult` to a PostgreSQL table |
| Agent dependency graph | Declare explicit agent-to-agent data dependencies |
| Distributed cancellation | Redis-backed cancellation for multi-process deployments |
| LLM routing cache | Cache LLM selection results for identical intents |
| Parallel retry | Retry failed agents in parallel with remaining pipeline |
| Cost budget enforcement | Abort if `total_cost_usd` exceeds a per-request limit |
