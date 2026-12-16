from pathlib import Path
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from market_mcp.domain.market import (
    GuaranteedPrice,
    MarketRow,
    find_guaranteed_price,
    find_market_price,
    load_market_data,
)
from market_mcp.tools.common import READ_ONLY


def register_market_tools(mcp: FastMCP, data_file: Path) -> None:
    """Register the market-price tools with the FastMCP server and load the market CSV once."""

    sanitized_data = load_market_data(data_file)

    @mcp.tool(
        name="get_guaranteed_price",
        title="Get Guaranteed Price",
        annotations=READ_ONLY
    )
    def get_guaranteed_price(
        variety: Annotated[
            str, Field(min_length=1, description="Rice variety, for example Samba or Nadu")
        ],
    ) -> list[GuaranteedPrice] | None:
        """Get the guaranteed price for a given rice variety."""
        rows = find_guaranteed_price(sanitized_data, variety)
        if rows is None:
            raise ValueError(f"No guaranteed price found for variety '{variety}'")

        return rows

    @mcp.tool(
        name="search_market_prices_by_variety_and_week",
        title="Search Market Prices by Variety and Week",
        annotations=READ_ONLY
    )
    def search_market_prices_by_variety_and_week(
        variety: Annotated[
            str, Field(min_length=1, description="Rice variety, for example Samba or Nadu")
        ],
        week: Annotated[
            int,
            Field(
                ge=1,
                description="Week number for which to retrieve market prices",
            ),
        ],
    ) -> MarketRow | None:
        """Search for market prices by rice variety and week."""

        row = find_market_price(sanitized_data, variety, week)

        if row is None:
            raise RuntimeError(f"No market price is found for '{variety}' in week {week}.")

        return row
