"""
orchestrator.py

The Intelligent Orchestrator — central brain of FlowSync AI.

Responsibilities:
  - Accept an OrchestrationRequest from the API layer.
  - Understand user intent via the DecisionEngine.
  - Select required agents via AgentSelector.
  - Build an execution plan via WorkflowPlanner.
  - Dispatch agents via AgentDispatcher (sequential and parallel).
  - Propagate context via OrchestratorContextManager.
  - Handle failures via FailureHandler + RetryManager.
  - Emit OrchestratorEvents at every lifecycle boundary.
  - Track execution via ExecutionManager.
  - Produce a structured OrchestrationResult.

The Orchestrator is the ONLY entry point for all AI agent execution.
Nothing in the application calls agents directly — everything goes
through the Orchestrator.

Integration with WorkflowEngine:
  The Orchestrator operates at a higher level than the WorkflowEngine.
  - WorkflowEngine: executes a pre-defined LangGraph workflow graph.
  - Orchestrator: dynamically selects, plans, and dispatches agents
    based on user intent, without requiring a pre-registered graph.

  The Orchestrator can delegate to the WorkflowEngine for structured
  multi-step workflows (e.g., "goal_planning") while handling ad-hoc
  requests directly through its own dispatch pipeline.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_types import AgentType
from app.agents.base.agent_result import AgentResult
from app.ai.factory import create_llm_service, create_memory_manager, register_default_tools
from app.ai.memory.vector_store import BaseVectorStore, NullVectorStore
from app.workflow.workflow_context import WorkflowContext
from app.workflow.workflow_engine import WorkflowEngine

from app.orchestrator.agent_selector import AgentSelector
from app.orchestrator.workflow_planner import WorkflowPlanner
from app.orchestrator.execution_manager import ExecutionManager
from app.orchestrator.agent_dispatcher import AgentDispatcher
from app.orchestrator.retry_manager import RetryManager, RetryPolicy, DEFAULT_RETRY_POLICY
from app.orchestrator.failure_handler import FailureHandler, RecoveryAction, FailureAnalysis
from app.orchestrator.decision_engine import DecisionEngine, OrchestrationDecision
from app.orchestrator.context_manager import OrchestratorContextManager
from app.orchestrator.orchestrator_events import (
    OrchestratorEvent,
    OrchestrationStartedEvent,
    OrchestrationCompletedEvent,
    OrchestrationFailedEvent,
    AgentsSelectedEvent,
    AgentSkippedEvent,
    PlanCreatedEvent,
    PlanUpdatedEvent,
    RetryStartedEvent,
    RetryExhaustedEvent,
    ContextUpdatedEvent,
    DecisionMadeEvent,
)
from app.orchestrator.orchestrator_exceptions import (
    OrchestratorException,
    OrchestratorValidationError,
    OrchestratorExecutionError,
    AgentSelectionError,
    OrchestratorTimeoutError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _new_id() -> str:
    return str(uuid.uuid4())


# ── Request / Result Models ───────────────────────────────────────────────────

@dataclass
class OrchestrationRequest:
    """
    Input to the Orchestrator.

    The caller builds this from the HTTP request and passes it to
    Orchestrator.run(). The Orchestrator never reads from the DB directly
    — all domain data is pre-loaded into the WorkflowContext by the caller.
    """
    user_id: str
    intent: str                                     # e.g., "plan_goal", "schedule", "review"
    workflow_context: WorkflowContext
    explicit_agents: list[AgentType] | None = None  # Override agent selection
    retry_policy: RetryPolicy | None = None
    timeout_seconds: float = 300.0
    allow_parallel: bool = True
    use_llm_routing: bool = False                   # Enable LLM-assisted agent selection
    use_llm_decision: bool = False                  # Enable LLM-assisted decision making
    context_hints: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class OrchestrationResult:
    """
    Output of the Orchestrator.

    Returned to the API layer after all agents have run.
    Contains the merged outputs of all completed agents plus
    full execution statistics.
    """
    orchestration_id: str
    success: bool
    intent: str
    user_id: str

    # Execution outcome
    agents_run: int = 0
    agents_succeeded: int = 0
    agents_failed: int = 0
    agents_skipped: int = 0

    # Merged agent outputs: agent_name → result.data
    agent_outputs: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Errors and warnings accumulated across all agents
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # Timing
    execution_time_seconds: float = 0.0
    started_at: datetime = field(default_factory=_utc_now)
    finished_at: datetime | None = None

    # Detailed execution statistics
    execution_summary: dict[str, Any] = field(default_factory=dict)
    context_stats: dict[str, Any] = field(default_factory=dict)

    # Failure report (populated when failures occurred)
    failure_report: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "orchestration_id": self.orchestration_id,
            "success": self.success,
            "intent": self.intent,
            "user_id": self.user_id,
            "counts": {
                "run": self.agents_run,
                "succeeded": self.agents_succeeded,
                "failed": self.agents_failed,
                "skipped": self.agents_skipped,
            },
            "agent_outputs": self.agent_outputs,
            "errors": self.errors,
            "warnings": self.warnings,
            "execution_time_seconds": round(self.execution_time_seconds, 3),
            "execution_summary": self.execution_summary,
            "context_stats": self.context_stats,
            "failure_report": self.failure_report,
        }


# ── Orchestrator ──────────────────────────────────────────────────────────────

class Orchestrator:
    """
    The Intelligent Orchestrator — central coordinator of all AI agents.

    One instance is created at application startup and shared across
    all requests. Each orchestration run is fully isolated by
    orchestration_id.

    Injection:
        orchestrator = Orchestrator(
            agent_registry=registry,
            workflow_engine=engine,   # optional — for structured workflows
        )

    Execution:
        result = await orchestrator.run(request)
    """

    def __init__(
        self,
        agent_registry: AgentRegistry,
        workflow_engine: WorkflowEngine | None = None,
        retry_policy: RetryPolicy | None = None,
    ) -> None:
        self._agent_registry = agent_registry
        self._workflow_engine = workflow_engine

        # Stateless collaborators — shared across all runs
        self._selector = AgentSelector(agent_registry)
        self._planner = WorkflowPlanner()
        self._failure_handler = FailureHandler()
        self._decision_engine = DecisionEngine(self._planner)
        self._default_retry_policy = retry_policy or DEFAULT_RETRY_POLICY

        # active orchestration_id → asyncio.Task (for cancellation)
        self._active_runs: dict[str, asyncio.Task] = {}

        logger.info("Orchestrator initialized.")

    # ── Primary Entry Point ───────────────────────────────────────────────────

    async def run(
        self,
        request: OrchestrationRequest,
        *,
        db: AsyncSession | None = None,
        vector_store: BaseVectorStore | None = None,
    ) -> OrchestrationResult:
        """
        Execute a full orchestration run.

        Lifecycle:
          1. Validate request
          2. Build orchestration_id and inject AI infrastructure
          3. Select agents
          4. Build execution plan via DecisionEngine
          5. Execute plan (sequential + parallel steps)
          6. For each agent: dispatch → on failure: retry or recover
          7. Merge outputs into context
          8. Produce OrchestrationResult

        Args:
            request:      OrchestrationRequest from the API layer.
            db:           Request-scoped AsyncSession for tool injection.
            vector_store: Optional vector store for memory tools.

        Returns:
            OrchestrationResult — always returned, never raises to the caller.
        """
        orchestration_id = _new_id()
        start_wall = time.perf_counter()
        started_at = _utc_now()

        # ── Validate ──────────────────────────────────────────────────────────
        if not request.user_id:
            raise OrchestratorValidationError("user_id is required.", orchestration_id)
        if not request.intent:
            raise OrchestratorValidationError("intent is required.", orchestration_id)

        # ── Build per-run collaborators ───────────────────────────────────────
        exec_manager = ExecutionManager(orchestration_id)
        retry_manager = RetryManager(
            orchestration_id=orchestration_id,
            policy=request.retry_policy or self._default_retry_policy,
        )
        ctx_manager = OrchestratorContextManager(
            context=request.workflow_context,
            orchestration_id=orchestration_id,
        )
        failure_analyses: list[FailureAnalysis] = []

        # ── Inject AI infrastructure ──────────────────────────────────────────
        llm_service = create_llm_service()
        memory_manager = create_memory_manager(
            session_id=orchestration_id,
            agent_name="orchestrator",
        )
        tool_registry = (
            register_default_tools(db, vector_store or NullVectorStore())
            if db is not None else None
        )
        request.workflow_context.inject_ai(
            llm_service=llm_service,
            memory_manager=memory_manager,
            tool_registry=tool_registry,  # type: ignore[arg-type]
        )

        dispatcher = AgentDispatcher(
            agent_registry=self._agent_registry,
            db=db,
        )

        # ── Emit started event ────────────────────────────────────────────────
        self._emit(OrchestrationStartedEvent(
            orchestration_id=orchestration_id,
            user_id=request.user_id,
            intent=request.intent,
            project_id=request.workflow_context.project_id,
        ))

        logger.info(
            "Orchestration started | id=%s | user=%s | intent=%s | timeout=%.0fs",
            orchestration_id, request.user_id, request.intent,
            request.timeout_seconds,
        )

        # ── Run with timeout ──────────────────────────────────────────────────
        try:
            task = asyncio.ensure_future(
                self._execute(
                    orchestration_id=orchestration_id,
                    request=request,
                    exec_manager=exec_manager,
                    retry_manager=retry_manager,
                    ctx_manager=ctx_manager,
                    dispatcher=dispatcher,
                    failure_analyses=failure_analyses,
                    llm_service=llm_service,
                )
            )
            self._active_runs[orchestration_id] = task

            try:
                await asyncio.wait_for(task, timeout=request.timeout_seconds)
            except asyncio.TimeoutError:
                task.cancel()
                # Await the cancelled task so it fully terminates before
                # the db session is released by FastAPI's get_db() dependency.
                await asyncio.gather(task, return_exceptions=True)
                raise OrchestratorTimeoutError(orchestration_id, request.timeout_seconds)
            finally:
                self._active_runs.pop(orchestration_id, None)

        except OrchestratorTimeoutError as exc:
            elapsed = time.perf_counter() - start_wall
            exec_manager.finish()
            self._emit(OrchestrationFailedEvent(
                orchestration_id=orchestration_id,
                user_id=request.user_id,
                error=str(exc),
                execution_time_seconds=elapsed,
            ))
            return self._build_result(
                orchestration_id=orchestration_id,
                request=request,
                exec_manager=exec_manager,
                ctx_manager=ctx_manager,
                failure_analyses=failure_analyses,
                success=False,
                errors=[str(exc)],
                elapsed=elapsed,
                started_at=started_at,
            )

        except OrchestratorException as exc:
            elapsed = time.perf_counter() - start_wall
            exec_manager.finish()
            self._emit(OrchestrationFailedEvent(
                orchestration_id=orchestration_id,
                user_id=request.user_id,
                error=exc.message,
                execution_time_seconds=elapsed,
            ))
            logger.error(
                "Orchestration failed | id=%s | error=%s",
                orchestration_id, exc.message, exc_info=True,
            )
            return self._build_result(
                orchestration_id=orchestration_id,
                request=request,
                exec_manager=exec_manager,
                ctx_manager=ctx_manager,
                failure_analyses=failure_analyses,
                success=False,
                errors=[exc.message],
                elapsed=elapsed,
                started_at=started_at,
            )

        # ── Success path ──────────────────────────────────────────────────────
        elapsed = time.perf_counter() - start_wall
        exec_manager.finish()

        # Partial success: some agents failed but at least one succeeded.
        # An empty run (no agents dispatched) is not a success.
        success = exec_manager.total_agents > 0 and (
            exec_manager.completed_count > 0 or exec_manager.failed_count == 0
        )

        self._emit(OrchestrationCompletedEvent(
            orchestration_id=orchestration_id,
            user_id=request.user_id,
            execution_time_seconds=elapsed,
            agents_run=exec_manager.total_agents,
            agents_succeeded=exec_manager.completed_count,
            agents_failed=exec_manager.failed_count,
            agents_skipped=exec_manager.skipped_count,
        ))

        logger.info(
            "Orchestration completed | id=%s | time=%.3fs | "
            "run=%d | ok=%d | fail=%d | skip=%d",
            orchestration_id, elapsed,
            exec_manager.total_agents,
            exec_manager.completed_count,
            exec_manager.failed_count,
            exec_manager.skipped_count,
        )

        return self._build_result(
            orchestration_id=orchestration_id,
            request=request,
            exec_manager=exec_manager,
            ctx_manager=ctx_manager,
            failure_analyses=failure_analyses,
            success=success,
            errors=[],
            elapsed=elapsed,
            started_at=started_at,
        )

    # ── Cancellation ─────────────────────────────────────────────────────────

    async def cancel(self, orchestration_id: str) -> bool:
        """Cancel an active orchestration run. Returns True if found."""
        task = self._active_runs.get(orchestration_id)
        if task is None or task.done():
            return False
        task.cancel()
        logger.info("Orchestration cancelled | id=%s", orchestration_id)
        return True

    @property
    def active_orchestration_ids(self) -> list[str]:
        return [oid for oid, t in list(self._active_runs.items()) if not t.done()]

    # ── Structured Workflow Delegation ────────────────────────────────────────

    async def run_workflow(
        self,
        workflow_name: str,
        context: WorkflowContext,
        *,
        db: AsyncSession | None = None,
        vector_store: BaseVectorStore | None = None,
        timeout: float = 300.0,
    ) -> Any:
        """
        Delegate to the WorkflowEngine for a pre-registered LangGraph workflow.

        Use this for structured multi-step workflows (e.g., "goal_planning")
        that have a fixed graph definition in the WorkflowRegistry.
        """
        if self._workflow_engine is None:
            raise OrchestratorExecutionError(
                "WorkflowEngine is not configured. "
                "Pass workflow_engine= to Orchestrator.__init__()."
            )
        return await self._workflow_engine.run(
            workflow_name=workflow_name,
            context=context,
            db=db,
            vector_store=vector_store,
            timeout=timeout,
        )

    # ── Private: Core Execution Loop ─────────────────────────────────────────

    async def _execute(
        self,
        orchestration_id: str,
        request: OrchestrationRequest,
        exec_manager: ExecutionManager,
        retry_manager: RetryManager,
        ctx_manager: OrchestratorContextManager,
        dispatcher: AgentDispatcher,
        failure_analyses: list[FailureAnalysis],
        llm_service: Any,
    ) -> None:
        """
        Core orchestration execution loop.

        1. Select agents
        2. Build decision (plan + strategy)
        3. Execute each plan step (sequential or parallel)
        4. Handle failures with retry + recovery
        5. Merge outputs into context after each step
        """
        # ── Step 1: Agent Selection ───────────────────────────────────────────
        selection = await self._selector.select(
            intent=request.intent,
            explicit_agents=request.explicit_agents,
            context_hints={
                "project_id": request.workflow_context.project_id,
                "goal_id": request.workflow_context.goal_id,
                "task_id": request.workflow_context.task_id,
                **request.context_hints,
            },
            llm_service=llm_service if request.use_llm_routing else None,
            orchestration_id=orchestration_id,
        )

        if not selection.agents:
            raise AgentSelectionError(
                f"No agents selected for intent '{request.intent}'.",
                orchestration_id,
            )

        self._emit(AgentsSelectedEvent(
            orchestration_id=orchestration_id,
            user_id=request.user_id,
            selected_agents=selection.agent_names(),
            selection_strategy=selection.strategy.value,
        ))

        # ── Step 2: Decision ──────────────────────────────────────────────────
        if request.use_llm_decision:
            decision = await self._decision_engine.decide_with_llm(
                selection=selection,
                intent=request.intent,
                context_hints=request.context_hints,
                llm_service=llm_service,
            )
        else:
            decision = self._decision_engine.decide(
                selection=selection,
                intent=request.intent,
                context_hints=request.context_hints,
                allow_parallel=request.allow_parallel,
            )

        self._emit(DecisionMadeEvent(
            orchestration_id=orchestration_id,
            user_id=request.user_id,
            decision_type="execution_plan",
            reasoning=decision.reasoning,
            outcome=f"agents={decision.plan.total_agents} steps={len(decision.plan.steps)}",
        ))
        self._emit(PlanCreatedEvent(
            orchestration_id=orchestration_id,
            user_id=request.user_id,
            total_steps=len(decision.plan.steps),
            parallel_groups=decision.plan.parallel_groups,
            plan_summary=f"agents={decision.plan.total_agents}",
        ))

        # ── Step 3: Execute Plan ──────────────────────────────────────────────
        for step in decision.plan.steps:
            if step.is_parallel and len(step.agents) > 1:
                await self._execute_parallel_step(
                    step_agents=step.agents,
                    orchestration_id=orchestration_id,
                    request=request,
                    decision=decision,
                    exec_manager=exec_manager,
                    retry_manager=retry_manager,
                    ctx_manager=ctx_manager,
                    dispatcher=dispatcher,
                    failure_analyses=failure_analyses,
                )
            else:
                for agent_type in step.agents:
                    should_abort = await self._execute_single_agent(
                        agent_type=agent_type,
                        orchestration_id=orchestration_id,
                        request=request,
                        decision=decision,
                        exec_manager=exec_manager,
                        retry_manager=retry_manager,
                        ctx_manager=ctx_manager,
                        dispatcher=dispatcher,
                        failure_analyses=failure_analyses,
                    )
                    if should_abort:
                        logger.warning(
                            "Orchestration aborting | id=%s | triggered by agent=%s",
                            orchestration_id, agent_type.value,
                        )
                        return

            # Dynamic re-planning after each step
            for agent_type in step.agents:
                result = exec_manager.get_result(agent_type)
                if result and result.next_agents:
                    updated = self._decision_engine.replan_after_agent(
                        decision, agent_type, result
                    )
                    if updated is not decision.plan:
                        self._emit(PlanUpdatedEvent(
                            orchestration_id=orchestration_id,
                            user_id=request.user_id,
                            reason=f"{agent_type.value} requested additional agents",
                            added_agents=[a.value for a in result.next_agents],
                        ))

    async def _execute_single_agent(
        self,
        agent_type: AgentType,
        orchestration_id: str,
        request: OrchestrationRequest,
        decision: OrchestrationDecision,
        exec_manager: ExecutionManager,
        retry_manager: RetryManager,
        ctx_manager: OrchestratorContextManager,
        dispatcher: AgentDispatcher,
        failure_analyses: list[FailureAnalysis],
    ) -> bool:
        """
        Execute one agent with retry logic.
        Returns True if the orchestration should abort.
        """
        agent_context = ctx_manager.build_agent_context(agent_type)
        attempt = 1

        while True:
            exec_manager.record_start(agent_type, attempt)

            result = await dispatcher.dispatch(
                agent_type=agent_type,
                context=agent_context,
                orchestration_id=orchestration_id,
                attempt=attempt,
                emit=self._emit,
            )

            if result.success:
                exec_manager.record_completion(agent_type, result)
                ctx_manager.merge_agent_result(agent_type, result)
                self._emit(ContextUpdatedEvent(
                    orchestration_id=orchestration_id,
                    user_id=request.user_id,
                    updated_by_agent=agent_type.value,
                    keys_updated=list(result.data.keys()),
                ))
                return False  # continue pipeline

            # ── Failure path ──────────────────────────────────────────────────
            is_critical = decision.is_critical(agent_type)
            retry_exhausted = not retry_manager.should_retry(agent_type.value, result)

            analysis = self._failure_handler.analyse(
                result,
                is_critical=is_critical,
                retry_exhausted=retry_exhausted,
            )
            recovery = self._decision_engine.decide_on_failure(decision, analysis)

            if recovery == RecoveryAction.RETRY and not retry_exhausted:
                delay = retry_manager.next_delay(agent_type.value)
                self._emit(RetryStartedEvent(
                    orchestration_id=orchestration_id,
                    user_id=request.user_id,
                    agent_name=agent_type.value,
                    attempt=attempt + 1,
                    delay_seconds=delay,
                    reason=analysis.reason,
                ))
                await retry_manager.wait(agent_type.value)
                attempt = retry_manager.increment(agent_type.value)
                exec_manager.record_failure(agent_type, result, will_retry=True)
                continue  # retry loop

            # Retry exhausted
            if retry_exhausted and recovery == RecoveryAction.RETRY:
                self._emit(RetryExhaustedEvent(
                    orchestration_id=orchestration_id,
                    user_id=request.user_id,
                    agent_name=agent_type.value,
                    total_attempts=attempt,
                    last_error=result.errors[0] if result.errors else result.message,
                ))
                failure_analyses.append(analysis)
                exec_manager.record_failure(agent_type, result)
                return False  # degrade and continue

            if recovery == RecoveryAction.SKIP:
                exec_manager.record_skip(agent_type, analysis.reason)
                self._emit(AgentSkippedEvent(
                    orchestration_id=orchestration_id,
                    user_id=request.user_id,
                    agent_name=agent_type.value,
                    reason=analysis.reason,
                ))
                failure_analyses.append(analysis)
                return False  # continue

            if recovery == RecoveryAction.DEGRADE:
                exec_manager.record_failure(agent_type, result)
                failure_analyses.append(analysis)
                return False  # continue with empty output

            # ABORT
            exec_manager.record_failure(agent_type, result)
            failure_analyses.append(analysis)
            return True

    async def _execute_parallel_step(
        self,
        step_agents: list[AgentType],
        orchestration_id: str,
        request: OrchestrationRequest,
        decision: OrchestrationDecision,
        exec_manager: ExecutionManager,
        retry_manager: RetryManager,
        ctx_manager: OrchestratorContextManager,
        dispatcher: AgentDispatcher,
        failure_analyses: list[FailureAnalysis],
    ) -> None:
        """Execute a group of agents in parallel. Failures are handled individually."""
        # Record start for all parallel agents before dispatching
        for agent_type in step_agents:
            exec_manager.record_start(agent_type, attempt=1)

        # Each parallel agent gets its own scoped context (correct agent_type metadata)
        tasks = [
            dispatcher.dispatch(
                agent_type=agent_type,
                context=ctx_manager.build_agent_context(agent_type),
                orchestration_id=orchestration_id,
                attempt=1,
                emit=self._emit,
            )
            for agent_type in step_agents
        ]

        results_list: list[AgentResult] = await asyncio.gather(*tasks)
        results = dict(zip(step_agents, results_list))

        for agent_type, result in results.items():
            if result.success:
                exec_manager.record_completion(agent_type, result)
                ctx_manager.merge_agent_result(agent_type, result)
            else:
                is_critical = decision.is_critical(agent_type)
                analysis = self._failure_handler.analyse(
                    result,
                    is_critical=is_critical,
                    retry_exhausted=True,  # no retry in parallel steps
                )
                failure_analyses.append(analysis)
                exec_manager.record_failure(agent_type, result)

    # ── Private: Result Building ──────────────────────────────────────────────

    def _build_result(
        self,
        orchestration_id: str,
        request: OrchestrationRequest,
        exec_manager: ExecutionManager,
        ctx_manager: OrchestratorContextManager,
        failure_analyses: list[FailureAnalysis],
        success: bool,
        errors: list[str],
        elapsed: float,
        started_at: datetime,
    ) -> OrchestrationResult:
        failure_report = (
            self._failure_handler.build_failure_report(failure_analyses, orchestration_id)
            if failure_analyses else {}
        )
        return OrchestrationResult(
            orchestration_id=orchestration_id,
            success=success,
            intent=request.intent,
            user_id=request.user_id,
            agents_run=exec_manager.total_agents,
            agents_succeeded=exec_manager.completed_count,
            agents_failed=exec_manager.failed_count,
            agents_skipped=exec_manager.skipped_count,
            agent_outputs=ctx_manager.all_agent_outputs(),
            errors=errors,
            warnings=[],
            execution_time_seconds=elapsed,
            started_at=started_at,
            finished_at=_utc_now(),
            execution_summary=exec_manager.to_summary(),
            context_stats=ctx_manager.execution_stats(),
            failure_report=failure_report,
        )

    # ── Private: Event Emission ───────────────────────────────────────────────

    def _emit(self, event: OrchestratorEvent) -> None:
        """
        Emit an orchestrator event.
        Currently logs at DEBUG and forwards to WebSocket.
        """
        logger.debug(
            "Orchestrator event | type=%s | orchestration=%s",
            event.event_type.value, event.orchestration_id,
        )
        try:
            from app.routers.ws_router import manager
            import asyncio
            import json
            
            # Use conversation_id as client_id if available, otherwise broadcast globally for now
            # Wait, the event doesn't have conversation_id directly, but the orchestration_id or user_id could be used.
            # We'll broadcast globally to the user_id or to a generic 'agent-logs' channel.
            # Let's send the event as JSON
            event_dict = {
                "type": event.event_type.value,
                "orchestration_id": event.orchestration_id,
                "user_id": event.user_id,
            }
            # Add specific fields based on event type
            if hasattr(event, "agent_name"):
                event_dict["agent_name"] = event.agent_name
            if hasattr(event, "status"):
                event_dict["status"] = event.status
            if hasattr(event, "reasoning"):
                event_dict["reasoning"] = event.reasoning
            if hasattr(event, "result_data"):
                event_dict["data"] = event.result_data

            msg = json.dumps(event_dict)
            
            # Determine client_id (using user_id)
            client_id = event.user_id
            
            # Fire and forget the broadcast
            loop = asyncio.get_running_loop()
            loop.create_task(manager.send_personal_message(msg, client_id))
        except Exception as e:
            logger.error(f"WebSocket emit failed: {e}")

    def __repr__(self) -> str:
        return (
            f"<Orchestrator "
            f"active={len(self.active_orchestration_ids)} "
            f"registry={self._agent_registry.count()}/{len(AgentType)}>"
        )
