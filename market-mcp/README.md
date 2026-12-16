# Market MCP

Market MCP is a read-only [Model Context Protocol (MCP)](https://modelcontextprotocol.io/)
server that provides rice market and government-guaranteed price data to AgriVibe. It reads
its data from a local CSV file. It does not call an external market API.

> **Demo data:** The checked-in `data/market_prices.csv` is made-up demo data, not current
> market information or real data.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- Docker with Compose v2 (optional, for running the project containers)

No API keys are required.

## Setup

From this directory:

```bash
uv sync
```

This installs the package and its development dependencies into the project environment.
`uv sync` creates `.venv` if needed.

## Configuration

| Environment variable | Required | Default | Description |
| --- | --- | --- | --- |
| `MARKET_DATA_FILE` | No | `data/market_prices.csv` in this project | Path to the market-price CSV file. Relative paths are resolved from the process working directory. |

The CLI and ASGI app load a `.env` file found from the current working directory. Exported
environment variables take precedence. To use a different file, for example:

```dotenv
MARKET_DATA_FILE=/absolute/path/to/market_prices.csv
```

Or pass `--data-file` to the CLI; that argument takes precedence over `MARKET_DATA_FILE`.
The CSV must have these columns: `variety`, `week`, `market_price_lkr_per_kg`,
`guaranteed_price_lkr_per_kg`, and `data_note`. The data is loaded when the server starts.

## Run

### MCP over HTTP

Since FieldSat runs on port 8001 and backend run on port 8000,  start the Market MCP server on port 8002: 

```bash
uv run market-mcp --transport http --host 127.0.0.1 --port 8002
```



The CLI defaults to **stdio** transport, intended for MCP clients that launch the server
process directly:

```bash
uv run market-mcp
```

The CLI also supports `--transport sse` for legacy HTTP clients. `--host` and `--port`
apply to HTTP and SSE transports.

### ASGI server

To run the ASGI app with Uvicorn:

```bash
uv run uvicorn market_mcp.asgi:app --host 127.0.0.1 --port 8002
```

This also serves MCP at <http://127.0.0.1:8002/mcp>.

### Docker Compose

From the repository root, build and start the service:

```bash
docker compose up --build market-mcp
```

Compose configures `MARKET_DATA_FILE=/app/data/market_prices.csv` inside the container.
The service listens on port 8002 on the Compose network; the root Compose file does not
publish that port to the host. The backend connects to it at
`http://market-mcp:8002/mcp`. View its logs with:

```bash
docker compose logs -f market-mcp
```

## MCP tools

- `search_market_prices_by_variety_and_week(variety, week)` returns the market price,
  guaranteed price, variety, week, and data note for one variety and week.
- `get_guaranteed_price(variety)` returns the guaranteed-price rows available for a variety.

Variety lookup ignores case and surrounding or repeated whitespace. An unknown variety or
week returns a tool error instead of an estimated price. The demo server instructions use
week 6 as the reference week: this week is week 6, last week is week 5, next week is week 7,
and two weeks from now is week 8. The checked-in CSV contains weeks 1–6, so week 7 or later
has no market-price row.

## Test

Run the test suite from this directory:

```bash
uv run pytest
```

The tests use temporary CSV fixtures and an in-process MCP client; they do not need API
keys or a running server. Optional static checks:

```bash
uv run ruff check .
uv run mypy
```
