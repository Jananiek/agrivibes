import pytest
from fastmcp import Client

from market_mcp.server import create_server


def test_server_rejects_csv_missing_required_columns(tmp_path) -> None:
    data_file = tmp_path / "invalid.csv"
    data_file.write_text("variety,week\nSamba,1\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Market CSV is missing columns"):
        create_server(data_file)
        
async def test_server_advertises_tools_and_uses_supplied_data_file(tmp_path) -> None:
    data_file = tmp_path / "prices.csv"
    data_file.write_text(
        "variety,week,market_price_lkr_per_kg,guaranteed_price_lkr_per_kg,data_note\n"
        "Samba,1,123,105,TEST FIXTURE\n",
        encoding="utf-8",
    )
    server = create_server(data_file)

    async with Client(server) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
        result = await client.call_tool(
            "search_market_prices_by_variety_and_week",
            {"variety": "Samba", "week": 1},
        )

    assert set(tools) == {
        "get_guaranteed_price",
        "search_market_prices_by_variety_and_week",
    }
    assert result.structured_content is not None
    assert result.structured_content["result"] == {
        "variety": "Samba",
        "week": 1,
        "market_price_lkr_per_kg": 123,
        "guaranteed_price_lkr_per_kg": 105,
        "data_note": "TEST FIXTURE",
    }
    assert tools["search_market_prices_by_variety_and_week"].annotations is not None
    assert tools["search_market_prices_by_variety_and_week"].annotations.read_only_hint is True