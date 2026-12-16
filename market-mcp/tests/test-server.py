"""The MCP surface: names, schemas, resources and prompts the server advertises."""

from market_mcp.config import get_settings
from market_mcp.server import create_server

mcp = create_server(get_settings().data_file)


def test_server_accepts_a_supplied_data_file(tmp_path):
    data_file = tmp_path / "prices.csv"
    data_file.write_text(
        "variety,week,market_price_lkr_per_kg,guaranteed_price_lkr_per_kg,data_note\n"
        "Samba,1,123,105,TEST FIXTURE\n",
        encoding="utf-8",
    )

    server = create_server(data_file)

    assert server is not None