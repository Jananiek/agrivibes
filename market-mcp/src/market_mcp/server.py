from pathlib import Path

from fastmcp import FastMCP

from market_mcp.tools.market import register_market_tools


def create_server(
data_file:Path) -> FastMCP:
    """Create a FastMCP server with market-price evidence from the given CSV file."""

    mcp=FastMCP(
        name="Market MCP",
        instructions="Read-only market-price evidence for Sri Lankan rice varieties from a made-up CSV."
            "Always identify returned prices as made-up data. "
            "Never invent a price when a requested variety or week is unavailable.",
        version="0.1.0",
        mask_error_details=True,
    )

    register_market_tools(mcp, data_file)
    return mcp
