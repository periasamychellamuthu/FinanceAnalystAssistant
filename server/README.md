# Finance Analyst Assistant Server

FastAPI backend for agent workflows.

## Local setup

```bash
uv sync --extra dev
uv run uvicorn app.main:app --reload
```

## Tests

```bash
uv run pytest
```

The summariser uses configured providers: Alpha Vantage for transcripts, yfinance for ticker/period resolution, and Gemini for card generation.

## Docker packaging

Build from the repository root so the image includes shared `config/` and `utils/` packages:

```bash
docker build -f server/Dockerfile -t finance-analyst-assistant:dev .
```

Run locally from the repository root:

```bash
docker run --rm -p 8080:8080 --env-file .env finance-analyst-assistant:dev
```
