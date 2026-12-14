import csv
from pathlib import Path

from fastmcp import FastMCP


def _load_market_data(data_file: Path) -> dict[tuple[str, int], dict[str, str | int]]:
    """Load and index the made-up market-price rows."""
    rows: dict[tuple[str, int], dict[str, str | int]] = {}

    with data_file.open(encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        required_columns = {
            "variety",
            "week",
            "market_price_lkr_per_kg",
            "guaranteed_price_lkr_per_kg",
            "data_note",
        }

        if reader.fieldnames is None or not required_columns.issubset(reader.fieldnames):
            raise RuntimeError(f"Invalid market CSV columns in {data_file}")

        for row in reader:
            variety = row["variety"].strip().lower()
            week = int(row["week"])

            rows[(variety, week)] = {
                "variety": row["variety"].strip(),
                "week": week,
                "market_price_lkr_per_kg": int(row["market_price_lkr_per_kg"]),
                "guaranteed_price_lkr_per_kg": int(
                    row["guaranteed_price_lkr_per_kg"]
                ),
                "data_note": row["data_note"].strip(),
            }
    return rows

def create_server(
data_file:Path) -> FastMCP:
    """Create a FastMCP server with market-price evidence from the given CSV file."""

    market_data= _load_market_data(data_file)

    mcp=FastMCP(
        name="Market MCP",
        instructions="Read-only market-price evidence for Sri Lankan rice varieties from a made-up CSV."
            "Always identify returned prices as made-up data. "
            "Never invent a price when a requested variety or week is unavailable.",
        version="0.1.0",
        mask_error_details=True,
    )
    return mcp
