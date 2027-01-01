# AgriVibe

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Docker with Compose v2
- OpenAI and Pinecone API keys
- Copernicus Data Space OAuth client credentials

## Run locally

```bash
cd fieldsat
uv sync
cp .env.example .env
uv run fieldsat --transport http --port 8001
```

```bash
cd market-mcp
uv sync
cp .env.example .env
uv uv run market-mcp --transport http --port 8002
```

```bash
cd backend
uv sync
cp .env.example .env
uv run fastapi dev
```

```bash
cd frontend
uv sync
cp .env.example .env
AGRIVIBE_BACKEND_MODE=lesson2 uv run python app.py
```

## Run with Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

The app runs at http://localhost:7860.

## Tests

```bash
cd backend && uv run pytest
cd frontend && uv run pytest
cd fieldsat && uv run pytest
cd market-mcp && uv run pytest
```

## Documentation

- [Deployment guide](docs/deployment-guid.md) — AWS ECS setup, deployment, verification, and rollback.
- [Evaluation report](docs/evaluation.md) — Automated and manual results, judge rubrics, traces, and evaluation limits.
- [Extension design](docs/extension.md) — Ask-first routing and Market Specialist design, integration, alternatives, trade-offs, and limitation.

## Demo

- Demo video: https://www.loom.com/share/d8b8f4ee1da54aea912a10b13a13226a
- Frontend URL: http://agrivibes-alb-506610630.ap-southeast-1.elb.amazonaws.com
