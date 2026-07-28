"""
graph/graph_builder.py

LangGraph-based workflow graph builder.

Responsibilities:
  - Provide a fluent API for defining workflow graphs (nodes + edges).
  - Wrap LangGraph's StateGraph so FlowSync workflows never import
    LangGraph directly — all LangGraph coupling is isolated here.
  - Compile graphs into executable CompiledGraph objects.
  - Support conditional edges for dynamic routing (e.g., skip a step
    if a previous step's output indicates it is unnecessary).

LangGraph integration:
  - Each workflow step is a LangGraph node.
  - The graph state is a TypedDict that carries WorkflowContext and
    WorkflowState as opaque fields (LangGraph manages the dict;
    FlowSync manages the objects inside it).
  - Conditional edges use the AgentResult.next_agents list to route
    dynamically after each step.

Node contract:
  Every node function must have the signature:
      async def node_fn(state: GraphState) -> GraphState

  The engine wraps BaseAgent.run() calls inside node functions so
  agents never know they are running inside a LangGraph graph.
"""

from __future__ import annotations

from typing import Any, Callable, Awaitable

from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph as CompiledGraph

from app.core.logging import get_logger

logger = get_logger(__name__)

# ── Graph State TypedDict ─────────────────────────────────────────────────────
# LangGraph requires a TypedDict as the state schema.
# We store our rich objects under well-known keys.

from typing import TypedDict


class GraphState(TypedDict, total=False):
    """
    LangGraph state dict for all FlowSync workflow graphs.

    Keys:
      workflow_context  — serialized WorkflowContext snapshot (dict)
      workflow_state    — serialized WorkflowState snapshot (dict)
      current_output    — the last step's AgentResult data dict
      routing_signal    — string key used by conditional edges
    """
    workflow_context: dict[str, Any]
    workflow_state: dict[str, Any]
    current_output: dict[str, Any]
    routing_signal: str


# Type alias for node functions
NodeFn = Callable[[GraphState], Awaitable[GraphState]]
ConditionFn = Callable[[GraphState], str]


# ── Graph Builder ─────────────────────────────────────────────────────────────

class WorkflowGraphBuilder:
    """
    Fluent builder for LangGraph-backed workflow graphs.

    Usage:
        builder = WorkflowGraphBuilder(name="goal_planning")
        builder.add_node("goal_understanding", goal_node_fn)
        builder.add_node("task_decomposition", task_node_fn)
        builder.add_edge("goal_understanding", "task_decomposition")
        builder.set_entry("goal_understanding")
        builder.set_finish("task_decomposition")
        graph = builder.compile()

    Conditional routing:
        builder.add_conditional_edge(
            source="goal_understanding",
            condition_fn=route_after_goal,   # returns a node name or END
            path_map={"decompose": "task_decomposition", "end": END},
        )
    """

    def __init__(self, name: str) -> None:
        self._name = name
        self._graph: StateGraph = StateGraph(GraphState)
        self._entry_point: str | None = None
        self._finish_points: list[str] = []
        self._node_names: list[str] = []

        logger.debug("WorkflowGraphBuilder created | name=%s", name)

    # ── Node Registration ─────────────────────────────────────────────────────

    def add_node(self, name: str, fn: NodeFn) -> WorkflowGraphBuilder:
        """
        Register a node with the graph.

        Args:
            name: Unique node identifier (matches step names in WorkflowState).
            fn:   Async function with signature (GraphState) -> GraphState.
        """
        self._graph.add_node(name, fn)
        self._node_names.append(name)
        logger.debug("Node added | graph=%s | node=%s", self._name, name)
        return self

    # ── Edge Registration ─────────────────────────────────────────────────────

    def add_edge(self, source: str, target: str) -> WorkflowGraphBuilder:
        """Add an unconditional edge from source to target."""
        self._graph.add_edge(source, target)
        logger.debug("Edge added | graph=%s | %s → %s", self._name, source, target)
        return self

    def add_conditional_edge(
        self,
        source: str,
        condition_fn: ConditionFn,
        path_map: dict[str, str],
    ) -> WorkflowGraphBuilder:
        """
        Add a conditional edge from source.

        Args:
            source:       Source node name.
            condition_fn: Function (GraphState) -> str that returns a key
                          from path_map to determine the next node.
            path_map:     Maps condition_fn return values to node names or END.
        """
        self._graph.add_conditional_edges(source, condition_fn, path_map)
        logger.debug(
            "Conditional edge added | graph=%s | source=%s | paths=%s",
            self._name, source, list(path_map.keys()),
        )
        return self

    # ── Entry / Finish ────────────────────────────────────────────────────────

    def set_entry(self, node_name: str) -> WorkflowGraphBuilder:
        """Set the entry point node (first node to execute)."""
        self._graph.set_entry_point(node_name)
        self._entry_point = node_name
        return self

    def set_finish(self, node_name: str) -> WorkflowGraphBuilder:
        """Add a finish edge from node_name to END."""
        self._graph.add_edge(node_name, END)
        self._finish_points.append(node_name)
        return self

    # ── Compilation ───────────────────────────────────────────────────────────

    def compile(self) -> CompiledGraph:
        """
        Compile the graph into an executable LangGraph CompiledGraph.

        Must be called after all nodes and edges are registered.
        The compiled graph is cached by WorkflowRegistry — this method
        should only be called once per workflow definition.

        Raises:
            ValueError: If no entry point has been set.
        """
        if self._entry_point is None:
            raise ValueError(
                f"WorkflowGraphBuilder '{self._name}': "
                "set_entry() must be called before compile()."
            )

        compiled = self._graph.compile()
        logger.info(
            "Graph compiled | name=%s | nodes=%d | entry=%s",
            self._name, len(self._node_names), self._entry_point,
        )
        return compiled

    # ── Introspection ─────────────────────────────────────────────────────────

    @property
    def name(self) -> str:
        return self._name

    @property
    def node_names(self) -> list[str]:
        return list(self._node_names)

    @property
    def entry_point(self) -> str | None:
        return self._entry_point

    def __repr__(self) -> str:
        return (
            f"<WorkflowGraphBuilder name={self._name!r} "
            f"nodes={len(self._node_names)} "
            f"entry={self._entry_point!r}>"
        )
