"""LangChain BaseChatModel that routes through Claude Code CLI via tmux."""
from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any, List, Optional, Sequence

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool

from .claude_code_bridge import ClaudeCodeBridge


class ClaudeCodeChatModel(BaseChatModel):
    """Chat model that sends prompts to Claude Code CLI via a tmux session.

    Implements LangChain's BaseChatModel interface so it can be used as a
    drop-in replacement for ChatAnthropic / ChatOpenAI in agent graphs.
    """

    bridge: ClaudeCodeBridge
    model_name: str = "claude-code"
    bound_tools: list[dict] = []

    class Config:
        arbitrary_types_allowed = True

    @property
    def _llm_type(self) -> str:
        return "claude-code-tmux"

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable:
        """Return a copy of this model with tools bound.

        Tool schemas are injected into the system prompt at generation time
        and tool calls are parsed from the response text.
        """
        schemas = []
        for t in tools:
            if isinstance(t, dict):
                schemas.append(t)
            else:
                schemas.append(convert_to_openai_tool(t))

        clone = deepcopy(self)
        clone.bound_tools = schemas
        return clone

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        system_parts: list[str] = []
        conversation_parts: list[str] = []

        for msg in messages:
            if isinstance(msg, SystemMessage):
                system_parts.append(msg.content)
            elif isinstance(msg, HumanMessage):
                conversation_parts.append(msg.content)
            elif isinstance(msg, AIMessage):
                conversation_parts.append(f"Assistant: {msg.content}")
            elif isinstance(msg, ToolMessage):
                tool_name = getattr(msg, "name", "unknown")
                conversation_parts.append(
                    f"Tool result for {tool_name}: {msg.content}"
                )
            else:
                # Fallback for any other message type
                conversation_parts.append(str(msg.content))

        # Inject tool schemas into system prompt if tools are bound
        if self.bound_tools:
            system_parts.append(self._format_tool_prompt())

        system_prompt = "\n\n".join(system_parts) if system_parts else ""
        user_message = "\n\n".join(conversation_parts) if conversation_parts else ""

        # Call the tmux bridge
        response_text = self.bridge.create_message(
            system=system_prompt,
            user_message=user_message,
        )

        # Parse tool calls from response if tools are bound
        if self.bound_tools:
            tool_calls, clean_text = self._parse_tool_calls(response_text)
            if tool_calls:
                ai_msg = AIMessage(
                    content=clean_text,
                    tool_calls=tool_calls,
                )
                return ChatResult(generations=[ChatGeneration(message=ai_msg)])

        ai_msg = AIMessage(content=response_text)
        return ChatResult(generations=[ChatGeneration(message=ai_msg)])

    def _format_tool_prompt(self) -> str:
        """Format bound tool schemas as a text section for the system prompt."""
        lines = [
            "## Available Tools",
            "You have access to the following tools. To call a tool, include a "
            "JSON block in your response with this exact format:",
            '```json',
            '{"tool_call": {"name": "tool_name", "arguments": {"arg1": "value1"}}}',
            '```',
            "",
            "You may call multiple tools by including multiple JSON blocks.",
            "",
            "Tools:",
        ]
        for schema in self.bound_tools:
            func = schema.get("function", schema)
            name = func.get("name", "unknown")
            desc = func.get("description", "")
            params = func.get("parameters", {})
            lines.append(f"- **{name}**: {desc}")
            lines.append(f"  Parameters: {json.dumps(params)}")
            lines.append("")
        return "\n".join(lines)

    def _parse_tool_calls(
        self, text: str
    ) -> tuple[list[dict], str]:
        """Extract tool_call JSON blocks from response text.

        Returns (tool_calls_list, remaining_text).
        """
        tool_calls = []
        clean_text = text

        # Try fenced code blocks first, then fall back to bare JSON
        fenced = re.finditer(
            r'```(?:json)?\s*(\{[^`]*?"tool_call"[^`]*?\})\s*```',
            text, re.DOTALL,
        )
        fenced_spans = set()
        for match in fenced:
            try:
                parsed = json.loads(match.group(1))
                tc = parsed.get("tool_call", parsed)
                tool_calls.append({
                    "name": tc["name"],
                    "args": tc.get("arguments", {}),
                    "id": f"call_{len(tool_calls)}",
                    "type": "tool_call",
                })
                fenced_spans.add(match.span())
                clean_text = clean_text.replace(match.group(0), "").strip()
            except (json.JSONDecodeError, KeyError):
                continue

        # Only try bare JSON if no fenced matches found
        if not fenced_spans:
            bare = re.finditer(
                r'(\{"tool_call"\s*:\s*\{[^}]*"name"\s*:[^}]*"arguments"\s*:\s*\{[^}]*\}\s*\}\s*\})',
                text, re.DOTALL,
            )
            for match in bare:
                try:
                    parsed = json.loads(match.group(0))
                    tc = parsed.get("tool_call", parsed)
                    tool_calls.append({
                        "name": tc["name"],
                        "args": tc.get("arguments", {}),
                        "id": f"call_{len(tool_calls)}",
                        "type": "tool_call",
                    })
                    clean_text = clean_text.replace(match.group(0), "").strip()
                except (json.JSONDecodeError, KeyError):
                    continue

        return tool_calls, clean_text
