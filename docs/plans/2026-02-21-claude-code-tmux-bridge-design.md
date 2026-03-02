# Claude Code via TMux Bridge for TradingAgents

**Date:** 2026-02-21
**Status:** Approved

## Problem

TradingAgents uses LLM API keys (Anthropic, OpenAI, Google) directly via LangChain wrappers. We want to add an option to route all LLM calls through Claude Code CLI via tmux instead, avoiding direct API key usage. A reference implementation exists in the `trading/` project.

## Decision

Add `claude_code` as a new provider in the existing factory pattern. Implement a custom LangChain `BaseChatModel` that internally uses a tmux bridge (adapted from `trading/src/trading/strategy/claude_bridge.py`).

## Architecture

```
Config: llm_provider: "claude_code"
  → Factory: create_llm_client("claude_code", model, ...)
    → ClaudeCodeClient(BaseLLMClient)
      → get_llm() returns ClaudeCodeChatModel(BaseChatModel)
        → _generate() calls ClaudeCodeBridge (tmux IPC)
```

## New Files

### 1. `tradingagents/llm_clients/claude_code_bridge.py`

Adapted from `trading/src/trading/strategy/claude_bridge.py`. Synchronous version (LangChain's `_generate` is sync). Manages a dedicated tmux session, writes prompts to temp files, sends `claude -p` commands, polls for output.

**Protocol:**
1. Write system prompt to `/tmp/tradingagents-claude/sys-{request_id}.txt`
2. Write user message to `/tmp/tradingagents-claude/user-{request_id}.txt`
3. Create tmux session `tradingagents-claude` if needed
4. Send: `claude -p --system-prompt-file sys.txt < user.txt > out.txt 2>&1; touch done`
5. Poll for done file (2s intervals, configurable timeout)
6. Read output, cleanup files

### 2. `tradingagents/llm_clients/claude_code_model.py`

Custom `BaseChatModel` subclass:

- **`_generate(messages, stop, **kwargs)`**: Converts LangChain messages to text, calls bridge, returns `ChatResult` with `AIMessage`
- **`bind_tools(tools)`**: Stores tool schemas, returns copy with tools bound
- **Tool schema injection**: Appends `[AVAILABLE TOOLS]` section to system prompt with JSON schemas and calling convention
- **Tool call parsing**: Detects `{"tool_call": {"name": ..., "arguments": ...}}` in response, returns `AIMessage` with `tool_calls` list

### 3. `tradingagents/llm_clients/claude_code_client.py`

Implements `BaseLLMClient`. Returns `ClaudeCodeChatModel` from `get_llm()`.

## Modified Files

### 4. `tradingagents/llm_clients/factory.py`

Add `"claude_code"` provider routing.

### 5. `tradingagents/llm_clients/validators.py`

Add `"claude_code"` to valid providers (accept any model name).

### 6. `tradingagents/default_config.py`

Add config keys: `claude_code_path`, `claude_code_timeout`, `claude_code_working_dir`.

## Message Conversion

| LangChain Message | Text Representation |
|---|---|
| SystemMessage | Written to `--system-prompt-file` |
| HumanMessage | User prompt body |
| AIMessage | `Assistant: {content}` |
| ToolMessage | `Tool result for {tool_name}: {content}` |

## Tool Binding Emulation

System prompt appendix when tools are bound:

```
## Available Tools
To call a tool, respond with JSON: {"tool_call": {"name": "tool_name", "arguments": {...}}}

Tools:
- tool_name: description
  Parameters: {json_schema}
```

Parsing: regex/JSON detection for `tool_call` blocks. On parse failure, return as plain text (graceful degradation).

## Config Example

```python
config = {
    "llm_provider": "claude_code",
    "deep_think_llm": "claude-opus-4-6",
    "quick_think_llm": "claude-sonnet-4-6",
    "claude_code_path": "claude",
    "claude_code_timeout": 180,
    "claude_code_working_dir": "/home/bar/Projects/TradingAgents",
}
```

## Error Handling

- **Timeout**: `TimeoutError` after configurable seconds
- **Empty response**: `RuntimeError`
- **Tool parse failure**: graceful degradation to plain text
- **File cleanup**: guaranteed via `finally` block

## Scope

- Existing providers (openai, anthropic, google, xai, ollama, openrouter) remain unchanged
- Zero changes to agent code — they continue using `llm.invoke()` and `llm.bind_tools()`
- Single-turn tool execution only; LangGraph handles the multi-turn loop
