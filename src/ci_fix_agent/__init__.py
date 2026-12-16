"""ci-fix-agent: a guarded coding agent that repairs failing CI runs."""

from .agent import Agent, AgentConfig, AgentResult
from .guardrails import Policy

__all__ = ["Agent", "AgentConfig", "AgentResult", "Policy"]
__version__ = "0.1.0"
