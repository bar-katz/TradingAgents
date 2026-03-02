# TradingAgents MCP Server Design

**Date:** 2026-03-01
**Status:** Approved

## Overview

Create an MCP (Model Context Protocol) server that exposes TradingAgents stock analysis as a tool callable from Claude Code. Single `analyze_stock` tool, stdio transport, synchronous execution.

## Architecture

Single file `mcp_server.py` at project root using `FastMCP` from the `mcp` Python SDK. Claude Code launches it as a subprocess via stdin/stdout.

```
Claude Code  --stdio-->  mcp_server.py  --imports-->  TradingAgentsGraph
                                                        |
                                                        v
                                                   propagate(ticker, date)
                                                        |
                                                        v
                                                   Trading decision (text)
```

## Tool: `analyze_stock`

**Parameters:**
- `ticker` (string, required) — Stock ticker symbol, e.g. "NVDA"
- `date` (string, required) — Analysis date in YYYY-MM-DD format
- `analysts` (array of strings, optional) — Analysts to use. Default: `["market", "social", "news", "fundamentals"]`
- `depth` (int, optional) — Max debate rounds. Default: 1

**Returns:** Full trading decision text from `propagate()`.

## Config Defaults

- `llm_provider`: `"claude_code"`
- `deep_think_llm`: `"claude-sonnet-4-6"`
- `quick_think_llm`: `"claude-haiku-4-5"`
- `backend_url`: `""`
- `data_vendors`: all `yfinance`

## Claude Code settings.json

```json
{
  "mcpServers": {
    "tradingagents": {
      "command": "python",
      "args": ["mcp_server.py"],
      "cwd": "/home/bar/Projects/TradingAgents"
    }
  }
}
```

## Error Handling

Exceptions from `propagate()` are caught and returned as error text in the tool response.

## Dependencies

- `mcp` Python SDK (add to pyproject.toml)
