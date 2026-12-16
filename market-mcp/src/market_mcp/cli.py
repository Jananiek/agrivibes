"""Command line entry point: pick the data source and the transport, then serve."""

import argparse
import logging
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from market_mcp.config import get_settings
from market_mcp.server import create_server

DEFAULT_DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "market_prices.csv"

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="market-mcp", description="Serve market prices over MCP.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http", "sse"],
        default="stdio",
        help="stdio: the client starts this process. http: serve on a URL. sse: legacy HTTP.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Address to listen on (http, sse)")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (http, sse)")

    parser.add_argument("--data-file", type=Path, default=None, help="Path to the market CSV file")

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    # Read .env from the working directory. Variables already set in the environment win.
    # Load before parse_args: the --demo default reads STEMLINK_MCP_DEMO.
    load_dotenv(find_dotenv(usecwd=True))
    args = parse_args(argv)
    # Logs go to stderr. With stdio, stdout carries the protocol and nothing else.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(message)s")

    settings = get_settings()
    data_file = args.data_file if args.data_file is not None else settings.data_file
    mcp = create_server(data_file)

    if args.transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
    else:
        mcp.run(transport=args.transport, host=args.host, port=args.port)
