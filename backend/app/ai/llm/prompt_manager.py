"""
prompt_manager.py

High-level prompt assembly layer used by LLMService and agents.

Responsibilities:
  - Load templates via PromptLoader
  - Substitute variables using Python str.format_map (safe, no eval)
  - Assemble system + user prompt pairs
  - Support prompt versioning
  - Provide fallback inline prompts when file templates are missing

Variable syntax in templates:
  {user_goal}        → replaced with context["user_goal"]
  {task_list}        → replaced with context["task_list"]
  Unknown keys are left as-is (no KeyError) via _SafeDict.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.llm.prompt_loader import PromptLoader
from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class _SafeDict(dict):
    """dict subclass that returns the key placeholder for missing keys."""
    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"


@dataclass(frozen=True)
class RenderedPrompt:
    """Fully assembled prompt ready to send to the LLM."""
    system_instruction: str
    user_message: str
    template_key: str
    version: str | None = None

    @property
    def combined(self) -> str:
        """Concatenated system + user for single-turn models."""
        return f"{self.system_instruction}\n\n{self.user_message}"


class PromptManager:
    """
    Assembles prompts from templates and runtime variables.

    Injected into LLMService. Agents never call this directly —
    they pass context dicts to LLMService which delegates here.
    """

    def __init__(
        self,
        loader: PromptLoader | None = None,
        settings: AISettings | None = None,
    ) -> None:
        self._loader = loader or PromptLoader()
        self._settings = settings or get_ai_settings()

    # ── Primary Assembly Methods ──────────────────────────────────────────────

    def build_agent_prompt(
        self,
        agent_name: str,
        variables: dict,
        system_override: str | None = None,
        version: str | None = None,
    ) -> RenderedPrompt:
        """
        Build a complete prompt for a named agent.

        Loads:
          - system/base_system.txt  (shared system instruction)
          - agent/{agent_name}.txt  (agent-specific user message template)

        Args:
            agent_name:      Matches filename in prompts/agent/ (e.g., "goal_understanding")
            variables:       Dict of {placeholder: value} for template substitution
            system_override: Replace the default system prompt entirely
            version:         Load a specific version (e.g., "v2")
        """
        system = system_override or self._load_system("base_system")
        user_template = self._load_agent(agent_name, version)
        user_message = self._render(user_template, variables)

        logger.debug("Built agent prompt | agent=%s | version=%s", agent_name, version)
        return RenderedPrompt(
            system_instruction=system,
            user_message=user_message,
            template_key=f"agent/{agent_name}",
            version=version,
        )

    def build_workflow_prompt(
        self,
        workflow_name: str,
        variables: dict,
        system_override: str | None = None,
        version: str | None = None,
    ) -> RenderedPrompt:
        """Build a prompt for a multi-step workflow template."""
        system = system_override or self._load_system("base_system")
        user_template = self._load_workflow(workflow_name, version)
        user_message = self._render(user_template, variables)

        logger.debug("Built workflow prompt | workflow=%s", workflow_name)
        return RenderedPrompt(
            system_instruction=system,
            user_message=user_message,
            template_key=f"workflow/{workflow_name}",
            version=version,
        )

    def build_inline_prompt(
        self,
        system_instruction: str,
        user_message: str,
        variables: dict | None = None,
    ) -> RenderedPrompt:
        """
        Build a prompt from inline strings (no file loading).
        Used for dynamic prompts that cannot be pre-templated.
        """
        rendered_user = self._render(user_message, variables or {})
        rendered_system = self._render(system_instruction, variables or {})
        return RenderedPrompt(
            system_instruction=rendered_system,
            user_message=rendered_user,
            template_key="inline",
        )

    def render_template(self, template: str, variables: dict) -> str:
        """Render a raw template string with variable substitution."""
        return self._render(template, variables)

    def list_agent_prompts(self) -> list[str]:
        return self._loader.list_available("agent")

    def list_workflow_prompts(self) -> list[str]:
        return self._loader.list_available("workflow")

    # ── Private ───────────────────────────────────────────────────────────────

    def _render(self, template: str, variables: dict) -> str:
        return template.format_map(_SafeDict(variables))

    def _load_system(self, name: str, version: str | None = None) -> str:
        if self._loader.exists("system", name, version):
            return self._loader.load_system(name, version)
        logger.debug("System prompt '%s' not found on disk, using default.", name)
        return _DEFAULT_SYSTEM_PROMPT

    def _load_agent(self, name: str, version: str | None = None) -> str:
        if self._loader.exists("agent", name, version):
            return self._loader.load_agent(name, version)
        logger.warning("Agent prompt '%s' not found on disk, using passthrough.", name)
        return "{input}"

    def _load_workflow(self, name: str, version: str | None = None) -> str:
        if self._loader.exists("workflow", name, version):
            return self._loader.load_workflow(name, version)
        logger.warning("Workflow prompt '%s' not found on disk, using passthrough.", name)
        return "{input}"


# ── Default Fallback System Prompt ────────────────────────────────────────────
_DEFAULT_SYSTEM_PROMPT = """\
You are FlowSync AI, an intelligent productivity assistant.
You help users understand their goals, decompose tasks, manage schedules,
and optimize their workflow. Always respond with structured, actionable output.
Be concise, precise, and helpful. When asked for JSON, return only valid JSON.
"""
