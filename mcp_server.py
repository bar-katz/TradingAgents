"""TradingAgents MCP Server — exposes stock analysis as a Claude Code tool."""
from __future__ import annotations

import sys
import traceback
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

from mcp.server.fastmcp import FastMCP
from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradingagents.default_config import DEFAULT_CONFIG

mcp = FastMCP("TradingAgents")


@mcp.tool()
def analyze_stock(
    ticker: str,
    date: str,
    analysts: Optional[list[str]] = None,
    depth: int = 1,
) -> str:
    """Run TradingAgents multi-agent analysis on a stock.

    Args:
        ticker: Stock ticker symbol (e.g. "NVDA", "AAPL")
        date: Analysis date in YYYY-MM-DD format
        analysts: Which analysts to use. Options: "market", "social", "news", "fundamentals". Default: all four.
        depth: Research depth / max debate rounds (1=shallow, 3=medium, 5=deep). Default: 1
    """
    if analysts is None:
        analysts = ["market", "social", "news", "fundamentals"]

    config = DEFAULT_CONFIG.copy()
    config["llm_provider"] = "claude_code"
    config["deep_think_llm"] = "claude-sonnet-4-6"
    config["quick_think_llm"] = "claude-haiku-4-5"
    config["backend_url"] = ""
    config["max_debate_rounds"] = depth
    config["max_risk_discuss_rounds"] = depth
    config["data_vendors"] = {
        "core_stock_apis": "yfinance",
        "technical_indicators": "yfinance",
        "fundamental_data": "yfinance",
        "news_data": "yfinance",
    }

    try:
        print(f"Starting analysis: {ticker} @ {date}, analysts={analysts}, depth={depth}", file=sys.stderr)
        ta = TradingAgentsGraph(
            selected_analysts=analysts,
            debug=False,
            config=config,
        )
        _state, decision = ta.propagate(ticker, date)
        return decision
    except Exception as exc:
        tb = traceback.format_exc()
        print(f"Analysis failed: {exc}\n{tb}", file=sys.stderr)
        return f"Analysis failed: {exc}\n\n{tb}"


def main():
    mcp.run()


if __name__ == "__main__":
    main()
