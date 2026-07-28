# Workflow Engine

The FlowSync Workflow Engine is the orchestration layer that coordinates all AI agent workflows. It wraps LangGraph as the execution backend and provides a complete lifecycle management system on top of it.

---

## Folder Structure

```
app/workflow/
├── graph/
│   ├── __init__.py
│   └── graph_builder.py        # LangGraph StateGraph wrapper (fluent builder API)
├── __init__.py                 # Package public API
├── workflow_engine.py          # Central coordinator — run, recover, cancel
├── workflow_registry.py        # Register and discover workflow definitions
├── workflow_context.py         # Shared data envelope for a workflow run
├── workflow_state.py           # Mutable runtime state (status, steps, outputs)
├── workflow_history.py         # Immutable execution records (audit trail)
├── workflow_events.py          # Immutable event objects (observability)
├── workflow_exceptions.py      # Exception hierarchy
├── execution_tracker.py        # Per-run statistics (tokens, timing, retries)
├── checkpoint_manager.py       # Save/restore execution state
└── README.md
```

---

## Workflow Lifecycle

```
PENDING → RUNNING → COMPLETED
                  → FAILED
                  → CANCELLED
RUNNING → PAUSED  → RUNNING (resume)
```

Every transition emits a `WorkflowEvent`. The `ExecutionTracker` consumes every event to build real-time statistics.

### Execution Phases (per `WorkflowEngine.run()`)

1. **Resolve** — look up the compiled LangGraph graph from `WorkflowRegistry`
2. **Build state** — create `WorkflowState` (PENDING)
3. **Inject AI** — call `create_llm_service()`, `create_memory_manager()`, `register_default_tools()` and inject into `WorkflowContext`
4. **Emit** `WorkflowStartedEvent`
5. **Transition** state → RUNNING
6. **Execute** — `compiled_graph.ainvoke(initial_state)` with timeout enforcement
7. **Merge** — sync final graph state back into `WorkflowState` and `WorkflowContext`
8. **Emit** `WorkflowCompletedEvent` or `WorkflowFailedEvent`
9. **Persist** `WorkflowHistoryEntry`
10. **Cleanup** — delete checkpoints on success

---

## LangGraph Integration

LangGraph is used as the execution engine. All LangGraph coupling is isolated inside `graph/graph_builder.py`. No other file imports LangGraph directly.

### Graph State

```python
class GraphState(TypedDict):
    workflow_context: dict   # WorkflowContext.to_snapshot()
    workflow_state:   dict   # WorkflowState.to_snapshot()
    current_output:   dict   # Last step's AgentResult.data
    routing_signal:   str    # Used by conditional edges
```

### Node Contract

Every workflow node function must have this signature:

```python
async def my_node(state: GraphState) -> GraphState:
    context = WorkflowContext.model_validate(state["workflow_context"])
    wf_state = WorkflowState.from_snapshot(state["workflow_state"])

    agent_context = context.to_agent_context()
    result = await my_agent.run(agent_context)

    wf_state.complete_step("my_step", output=result.data)
    context.store_agent_output("my_step", result.data)

    return {
        **state,
        "workflow_state": wf_state.to_snapshot(),
        "workflow_context": context.to_snapshot(),
        "current_output": result.data,
    }
```

### Conditional Routing

```python
def route_after_goal(state: GraphState) -> str:
    output = state.get("current_output", {})
    return "decompose" if output.get("has_tasks") else "end"

builder.add_conditional_edge(
    source="goal_understanding",
    condition_fn=route_after_goal,
    path_map={"decompose": "task_decomposition", "end": END},
)
```

---

## Checkpoint Strategy

Checkpoints are saved after every successful step by the node function itself (or by the engine wrapper). This enables:

- **Recovery**: restart from the last completed step after a transient failure
- **Pause/Resume**: pause mid-execution and resume later
- **Debugging**: inspect full state at any step boundary

```python
# Inside a node function, after a successful agent run:
await checkpoint_manager.save(wf_state, context)
```

On recovery:
```python
state = await engine.recover(workflow_id="...", db=db)
```

The `InMemoryCheckpointManager` is the default. Replace with a Redis or PostgreSQL implementation for production multi-instance deployments.

---

## Execution Tracking

`ExecutionTracker` accumulates per-step and workflow-level statistics:

- Wall-clock execution time per step
- LLM calls, input/output tokens, cost (USD) per step
- Tool call counts per step
- Retry counts per step
- Error and warning lists

Node functions report LLM usage via:
```python
tracker.record_llm_call(
    step_name="goal_understanding",
    input_tokens=response.token_usage.input_tokens,
    output_tokens=response.token_usage.output_tokens,
    cost_usd=response.token_usage.estimated_cost_usd,
)
```

---

## How Future Agents Plug In

Each of the 20 agents becomes a node function in one or more workflow graphs:

```python
# In app/workflow/workflows/goal_planning.py

from app.workflow.workflow_registry import registry
from app.workflow.graph.graph_builder import WorkflowGraphBuilder, GraphState
from app.workflow.workflow_context import WorkflowContext
from app.workflow.workflow_state import WorkflowState

@registry.register("goal_planning", description="Full goal planning pipeline")
def build_goal_planning() -> WorkflowGraphBuilder:
    builder = WorkflowGraphBuilder("goal_planning")

    builder.add_node("goal_understanding", _goal_understanding_node)
    builder.add_node("task_decomposition", _task_decomposition_node)
    builder.add_node("dependency_analysis", _dependency_node)

    builder.set_entry("goal_understanding")
    builder.add_edge("goal_understanding", "task_decomposition")
    builder.add_edge("task_decomposition", "dependency_analysis")
    builder.set_finish("dependency_analysis")

    return builder


async def _goal_understanding_node(state: GraphState) -> GraphState:
    from app.agents.goal_understanding.agent import GoalUnderstandingAgent

    context = WorkflowContext.model_validate(state["workflow_context"])
    wf_state = WorkflowState.from_snapshot(state["workflow_state"])

    agent = GoalUnderstandingAgent(llm_service=context.require_llm())
    agent_ctx = context.to_agent_context()
    result = await agent.run(agent_ctx)

    wf_state.complete_step("goal_understanding", output=result.data)
    context.store_agent_output("goal_understanding", result.data)

    return {
        **state,
        "workflow_state": wf_state.to_snapshot(),
        "workflow_context": context.to_snapshot(),
        "current_output": result.data,
    }
```

The workflow is then executed via:
```python
engine = WorkflowEngine()
final_state = await engine.run(
    workflow_name="goal_planning",
    context=WorkflowContext(user_id="...", workflow_name="goal_planning"),
    db=db_session,
    timeout=300.0,
)
```

---

## Scalability Considerations

| Concern | Current | Production Path |
|---|---|---|
| Checkpoint storage | In-memory | Redis or PostgreSQL |
| History storage | In-memory | PostgreSQL (workflow_history table) |
| Active run tracking | In-process dict | Redis distributed lock |
| Event bus | Synchronous | AsyncIO queue → WebSocket / Kafka |
| Graph compilation | Per-process cache | Shared cache (no change needed) |
| Concurrency | asyncio tasks | Celery / ARQ for long-running workflows |

---

## Future Improvements

- **PostgreSQL history store** — persist `WorkflowHistoryEntry` to a `workflow_history` table
- **Redis checkpoint manager** — survive process restarts
- **WebSocket event streaming** — push `WorkflowEvent` objects to the frontend in real time
- **Workflow versioning migration** — tooling to migrate in-flight workflows between versions
- **Distributed tracing** — propagate `workflow_id` and `request_id` as OpenTelemetry span attributes
- **Workflow scheduling** — trigger workflows on a cron schedule via APScheduler
