from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client

from market_mcp.server import create_server


@pytest.fixture
def prices_file(tmp_path: Path) -> Path:
    path = tmp_path / "prices.csv"
    path.write_text(
        "variety,week,market_price_lkr_per_kg,guaranteed_price_lkr_per_kg,data_note\n"
        "Samba,1,123,105,TEST FIXTURE\n"
        "Samba,2,130,105,TEST FIXTURE\n",
        encoding="utf-8",
    )
    return path


async def call_tool(
    prices_file: Path, name: str, arguments: dict[str, Any]
):
    async with Client(create_server(prices_file)) as client:
        return await client.call_tool(name, arguments, raise_on_error=False)


async def test_search_returns_matching_market_row(prices_file: Path) -> None:
    result = await call_tool(
        prices_file,
        "search_market_prices_by_variety_and_week",
        {"variety": "Samba", "week": 1},
    )

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["result"] == {
        "variety": "Samba",
        "week": 1,
        "market_price_lkr_per_kg": 123,
        "guaranteed_price_lkr_per_kg": 105,
        "data_note": "TEST FIXTURE",
    }


async def test_get_guaranteed_price_returns_matching_rows(prices_file: Path) -> None:
    result = await call_tool(
        prices_file, "get_guaranteed_price", {"variety": "Samba"}
    )

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["result"] == [
        {"variety": "Samba", "guaranteed_price_lkr_per_kg": 105},
        {"variety": "Samba", "guaranteed_price_lkr_per_kg": 105},
    ]


async def test_tool_normalizes_variety_for_lookup(prices_file: Path) -> None:
    result = await call_tool(
        prices_file,
        "search_market_prices_by_variety_and_week",
        {"variety": "  samba  ", "week": 1},
    )

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["result"]["variety"] == "Samba"


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("get_guaranteed_price", {"variety": "Unknown"}),
        (
            "search_market_prices_by_variety_and_week",
            {"variety": "Samba", "week": 99},
        ),
        (
            "search_market_prices_by_variety_and_week",
            {"variety": "Samba", "week": 0},
        ),
        (
            "search_market_prices_by_variety_and_week",
            {"variety": "", "week": 1},
        ),
    ],
)
async def test_tools_report_unknown_data_or_invalid_arguments(
    prices_file: Path, name: str, arguments: dict[str, Any]
) -> None:
    result = await call_tool(prices_file, name, arguments)

    assert result.is_error is True
