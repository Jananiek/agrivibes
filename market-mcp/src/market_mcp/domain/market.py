"""Market data loading and lookup rules."""

import csv
import unicodedata
from pathlib import Path
from typing import TypedDict


class MarketRow(TypedDict):
    variety: str
    week: int
    market_price_lkr_per_kg: int
    guaranteed_price_lkr_per_kg: int
    data_note: str


class GuaranteedPrice(TypedDict):
    variety: str
    guaranteed_price_lkr_per_kg: int


MarketData = dict[tuple[str, int], MarketRow]


def normalize_variety(variety: str) -> str:
    """Normalize a variety for safe, case-insensitive lookup."""
    normalized = unicodedata.normalize("NFKC", variety)
    return " ".join(normalized.split()).lower()


def load_market_data(data_file: Path) -> MarketData:
    """Load and index the market CSV."""
    rows: MarketData = {}
    required_columns = {
        "variety",
        "week",
        "market_price_lkr_per_kg",
        "guaranteed_price_lkr_per_kg",
        "data_note",
    }

    with data_file.open(encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)

        if reader.fieldnames is None:
            raise RuntimeError(f"Market CSV has no header: {data_file}")

        missing = required_columns - set(reader.fieldnames)
        if missing:
            raise RuntimeError(f"Market CSV is missing columns {sorted(missing)}: {data_file}")

        for line_number, row in enumerate(reader, start=2):
            try:
                raw_variety = row["variety"].strip()
                normalized_variety = normalize_variety(raw_variety)
                week = int(row["week"])
                market_price = int(row["market_price_lkr_per_kg"])
                guaranteed_price = int(row["guaranteed_price_lkr_per_kg"])
                data_note = row["data_note"].strip()
            except (KeyError, TypeError, ValueError) as error:
                raise RuntimeError(f"Invalid market CSV row {line_number}: {data_file}") from error

            rows[(normalized_variety, week)] = {
                "variety": raw_variety,
                "week": week,
                "market_price_lkr_per_kg": market_price,
                "guaranteed_price_lkr_per_kg": guaranteed_price,
                "data_note": data_note,
            }

    return rows


def find_market_price(
    rows: MarketData,
    variety: str,
    week: int,
) -> MarketRow | None:
    """Find one market price by variety and week."""
    return rows.get((normalize_variety(variety), week))


def find_guaranteed_price(
    rows: MarketData,
    variety: str,
) -> list[GuaranteedPrice] | None:
    """Find all rows containing the guaranteed price for a variety."""
    normalized_variety = normalize_variety(variety)
    results = []

    for (row_variety, _week), row in rows.items():
        if row_variety == normalized_variety:
            results.append(
                {
                    "variety": row["variety"],
                    "guaranteed_price_lkr_per_kg": row["guaranteed_price_lkr_per_kg"],
                }
            )

    return results if results else None
