from pathlib import Path

from fastmcp import FastMCP

from market_mcp.tools.market import register_market_tools


def create_server(
data_file:Path) -> FastMCP:
    """Create a FastMCP server with market-price evidence from the given CSV file."""

    mcp=FastMCP(
        name="Market MCP",
        instructions=(
            "Read-only market-price evidence for Sri Lankan rice varieties from a made-up CSV. "
            "The demo reference week is week 6. "
            '"now", "today", "this week", and "current week" mean week 6. '
            '"last week" and "previous week" mean week 5. '
            '"next week", "upcoming week", and "following week" mean week 7. '
            '"two weeks from now", "wait two weeks", and "week after next" mean week 8. '
            "The CSV contains only weeks 1 through 6. "
            "Never invent a price when a requested variety or week is unavailable."
        ),
        version="0.1.0",
        mask_error_details=True,
    )

    register_market_tools(mcp, data_file)
    return mcp
