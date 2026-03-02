"""LLM client that routes through Claude Code CLI via tmux."""
from typing import Any, Optional

from .base_client import BaseLLMClient
from .claude_code_bridge import ClaudeCodeBridge
from .claude_code_model import ClaudeCodeChatModel


class ClaudeCodeClient(BaseLLMClient):
    """Client that uses Claude Code CLI via tmux instead of direct API calls."""

    def __init__(self, model: str, base_url: Optional[str] = None, **kwargs):
        super().__init__(model, base_url, **kwargs)

    def get_llm(self) -> Any:
        """Return a ClaudeCodeChatModel backed by the tmux bridge."""
        bridge = ClaudeCodeBridge(
            claude_path=self.kwargs.get("claude_code_path", "claude"),
            timeout=self.kwargs.get("claude_code_timeout", 180),
            working_dir=self.kwargs.get("claude_code_working_dir"),
        )
        return ClaudeCodeChatModel(
            bridge=bridge,
            model_name=self.model,
        )

    def validate_model(self) -> bool:
        """Any model name is accepted — the CLI uses its own default."""
        return True
