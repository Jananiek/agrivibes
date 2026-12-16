from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel

from agrivibe.agents.market.prompts import SYSTEM_PROMPT
from agrivibe.core.mcp import MarketMCP, pick_tools


def build_market_agent(model: BaseChatModel, market: MarketMCP, guardrails=()):
    """Builds the Market Agent: reports rice market prices and government guaranteed prices.

    Args:
        model: The chat model that reads the market data and writes the summary.
        market: The MarketMCP server's tools and instructions. This agent keeps search_market_prices_by_variety_and_week, get_guaranteed_price
            and its prompt ends with the server's instructions.
        guardrails: Middleware around the MarketMCP calls, such as the tool-output fence.

    Returns:
        A compiled agent graph. Run it with `ainvoke`
        because MCP tools are async. The result's final message is the market-price summary
    """
    return create_agent(
        model,
        tools=pick_tools(market.tools, "search_market_prices_by_variety_and_week",
            "get_guaranteed_price"),
        system_prompt=market.prompt(SYSTEM_PROMPT),
        middleware=[*guardrails], 
        name="market_agent",
    )