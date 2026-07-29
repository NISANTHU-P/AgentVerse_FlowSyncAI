# FlowSync AI — Multi-Agent Productivity Operating System

A full-stack AI-powered productivity platform built with **FastAPI + React**, where every user action is handled by a network of specialized AI agents coordinated by an intelligent orchestrator.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, Python (3.12+), Uvicorn, WebSockets |
| Frontend | React 19, TypeScript, Vite, TailwindCSS (v4), React Router DOM, Lucide React, React Markdown |
| Database / ORM | PostgreSQL (asyncpg), SQLAlchemy (async), Alembic |
| Auth & Config | JSON Web Tokens (python-jose), bcrypt (passlib), python-dotenv, pydantic-settings |
| LLM | Groq API — `llama-3.3-70b-versatile` / `llama-3.1-8b-instant` |
| Vector Memory | ChromaDB |
| AI Framework | LangGraph, LangChain |

---

## Running the Project

```bash
# Backend
cd backend
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev        # http://localhost:5173
```

---

## AI Concepts & Architecture

### 1. Multi-Agent System (MAS)

The core idea: instead of one monolithic AI, the system has **20 specialized agents**, each responsible for a single concern. They are grouped into tiers:

| Tier | Agents |
|---|---|
| Planning | Goal Understanding, Task Decomposition, Dependency Analysis, Priority Optimization |
| Scheduling | Time Estimation, Smart Scheduler, Calendar Integration |
| Execution | Focus Management, Context Recovery, Notification & Reminder |
| Intelligence | Research Assistant, Progress Monitoring, Risk Prediction, Productivity Analytics |
| Learning | Habit & Behavior, Team Collaboration, Communication |
| Reporting | Documentation, Reflection |

Each agent inherits from `BaseAgent` and implements a single `execute()` method. The base class handles timeout enforcement, error recovery, structured logging, and DB persistence automatically — agents only contain domain logic.

---

### 2. Orchestrator (Central Brain)

`app/orchestrator/orchestrator.py`

The Orchestrator is the **only entry point** for all AI execution. Nothing calls agents directly. Its pipeline per request:

```
User Request
    → Intent parsing
    → Agent Selection (AgentSelector)
    → Execution Planning (WorkflowPlanner + DecisionEngine)
    → Dispatch agents (sequential or parallel)
    → Retry / Recover on failure
    → Merge outputs into context
    → Return OrchestrationResult
```

Key behaviors:
- **Dynamic re-planning** — after each agent runs, if it signals `next_agents`, the plan is updated on the fly
- **Parallel execution** — independent agents in the same tier run concurrently via `asyncio.gather`
- **Timeout enforcement** — each orchestration run has a configurable wall-clock timeout
- **Cancellation** — any active run can be cancelled by `orchestration_id`

---

### 3. LLM Integration (Groq / LLaMA)

`app/ai/llm/groq_client.py`

The system uses **Groq's API** to run open-source LLaMA models at high speed. The client is a thread-safe singleton with:

- **Exponential backoff retries** via `tenacity` — automatically retries on transient failures
- **Streaming support** — token-by-token streaming for the AI chat interface
- **Configurable generation params** — temperature, top_p, max_tokens per agent call
- Two models: a large model (`llama-3.3-70b`) for complex reasoning, a fast model (`llama-3.1-8b`) for quick tasks

The `LLMService` wraps the client and adds prompt management, token counting, and cost estimation on top.

---

### 4. Prompt Engineering

`app/ai/llm/prompt_manager.py` + `app/ai/prompts/`

Prompts are stored as `.txt` files, not hardcoded strings. The `PromptLoader` reads them from disk with a TTL-based cache (default 5 min). The `PromptManager` handles:

- **System prompts** — define agent persona and constraints
- **Agent-specific prompts** — task decomposition, goal understanding, risk prediction, etc.
- **Workflow prompts** — multi-step goal planning, weekly review
- Variable interpolation into prompt templates at runtime

---

### 5. Three-Layer Memory System

`app/ai/memory/`

Each agent session gets a `MemoryManager` that unifies three memory types:

| Memory Type | Class | Purpose |
|---|---|---|
| Conversation Memory | `ConversationMemory` | Stores the turn-by-turn chat history for the current session. Sliding window with LLM-based summarization when it overflows. |
| Working Memory | `WorkingMemory` | Ephemeral key-value scratchpad for the current agent run. TTL-based expiry. Used to pass intermediate results between steps. |
| Long-term Memory | `BaseVectorStore` (ChromaDB) | Semantic vector store. Agents embed and persist important information here. Searched by similarity at query time. |

When conversation history grows too large, it is **summarized by the LLM** and the summary is stored in long-term vector memory — compressing tokens while preserving meaning.

---

### 6. Vector Store & Semantic Search

`app/ai/memory/vector_store.py`

Built on **ChromaDB**. Agents can:
- `store_long_term(content)` — embed text and persist it
- `search_long_term(query, top_k=5)` — find semantically similar documents

This powers the Documentation agent (stores project docs) and the Research Assistant (retrieves relevant context). The interface follows the Dependency Inversion Principle — the system can swap ChromaDB for Pinecone or pgvector without touching agent code.

---

### 7. LangGraph Workflow Engine

`app/workflow/workflow_engine.py`

For **structured multi-step workflows** (e.g., full goal planning), the system uses **LangGraph** — a graph-based execution framework built on LangChain.

- Workflows are defined as directed graphs where each **node = one agent**
- The engine calls `graph.ainvoke(initial_state)` to run the full graph
- **Checkpointing** — state is saved after every successful node so interrupted workflows can be resumed
- **Workflow history** — every run is persisted with timing, token usage, and cost
- The Orchestrator delegates to the WorkflowEngine for pre-registered graphs, while handling ad-hoc requests itself

---

### 8. Agent Selection & Routing

`app/orchestrator/agent_selector.py`

Given a user intent (e.g., `"plan_goal"`, `"schedule"`, `"review"`), the selector maps it to the right set of agents. Two modes:

- **Rule-based routing** — fast, deterministic intent → agent mapping (default)
- **LLM-assisted routing** — the LLM reads the intent and context hints and decides which agents to invoke (enabled via `use_llm_routing=True`)

---

### 9. Decision Engine & Failure Handling

`app/orchestrator/decision_engine.py` + `app/orchestrator/failure_handler.py`

The `DecisionEngine` builds the execution plan and decides recovery strategy when agents fail:

- **RETRY** — transient failure, retry with exponential backoff
- **SKIP** — non-critical agent, skip and continue pipeline
- **DEGRADE** — continue with empty output from this agent
- **ABORT** — critical failure, stop the entire orchestration

The `RetryManager` tracks per-agent attempt counts and enforces the retry policy (max retries, delay, backoff multiplier).

---

### 10. Tool Use (Function Calling)

`app/ai/tools/`

Agents can call **structured tools** to interact with the database and external systems. Tools are registered in a singleton `ToolRegistry` and re-bound to the current request's DB session on every request. Available tool categories:

- **Task tools** — get tasks, update status, fetch dependencies
- **Project tools** — get projects, goals
- **Calendar tools** — get events, check availability
- **Notification tools** — send and read notifications
- **Analytics tools** — work sessions, progress logs, productivity summary
- **Documentation tools** — store/search/retrieve documents from vector store

This is the AI equivalent of **function calling** — agents decide when to call a tool, pass arguments, and incorporate the result into their reasoning.

---

### 11. Agent Context & Result Propagation

`app/agents/base/agent_context.py` + `app/orchestrator/context_manager.py`

A `WorkflowContext` object travels through the entire pipeline. After each agent runs, its output is **merged back into the shared context** so downstream agents can read it. This is how agents communicate — the Task Decomposition agent's output becomes the input for the Dependency Analysis agent, and so on.

The `OrchestratorContextManager` tracks all agent outputs and exposes them as a unified dict at the end.

---

## AI Flow — End to End

```
User sends request (e.g., "Plan my goal: Launch a product")
        ↓
API Layer (ai_router.py) builds OrchestrationRequest
        ↓
Orchestrator.run()
    ├── AgentSelector → picks [GoalUnderstanding, TaskDecomposition, Dependency, Priority, TimeEstimation, Scheduler]
    ├── DecisionEngine → builds execution plan (some sequential, some parallel)
    ├── AI Factory → injects LLMService + MemoryManager + ToolRegistry into context
    └── For each agent:
            ├── BaseAgent.run() → initialize → validate → execute → post_process → cleanup
            ├── Agent calls LLM with its prompt + conversation history
            ├── Agent optionally calls tools (DB queries, calendar checks)
            ├── Agent stores results in working memory
            ├── Result merged into WorkflowContext
            └── On failure → RetryManager → FailureHandler → RETRY / SKIP / DEGRADE / ABORT
        ↓
OrchestrationResult (merged outputs from all agents)
        ↓
API response → Frontend renders structured plan
```

---

## Frontend

React 19 SPA with:
- `@tanstack/react-query` — server state, caching, background refetch
- `react-hook-form` + `zod` — type-safe form validation
- `react-markdown` + `rehype-highlight` — renders LLM markdown responses with syntax highlighting
- `AuthContext` — JWT-based auth with refresh token flow
- Pages: Dashboard, Projects, Tasks, Goals, Calendar, AI Assistant, Analytics, Workflow, Work Sessions, Notifications

The **AI Assistant page** streams responses token-by-token from the backend using the Groq streaming API.
