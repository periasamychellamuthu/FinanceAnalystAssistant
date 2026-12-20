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

The News Sentiment Agent adds `POST /api/agents/news-sentiment`. It resolves a company name to a ticker through the ticker-fetching tool, accepts `news_count` with a maximum of 10, uses PostgreSQL only for that tool's one-hour ticker cache when `DATABASE_URL` is configured, initializes the cache schema during application startup, uses an async PostgreSQL connection pool for runtime reads/writes, then runs hybrid news retrieval: Round 1 fetches live yfinance/Yahoo Finance news, and Round 2 uses Tavily web search if fewer than the requested articles pass the Gemini quality gate. `TAVILY_API_KEY` is required whenever Round 2 is needed. The same Gemini article judge call scores quality and assigns per-article Positive/Negative/Neutral potential market impact, so there is no separate impact-analysis model call; overall impact is aggregated from accepted article impacts. Responses include provider trace metadata and `found_via` article provenance. The common chat orchestrator can route company-news sentiment requests to the same runtime through `run_news_sentiment`.

## Docker packaging

Build from the repository root so the image includes shared `config/` and `utils/` packages:

```bash
docker build -f server/Dockerfile -t finance-analyst-assistant:dev .
```

Run locally from the repository root:

```bash
docker run --rm -p 8080:8080 --env-file .env finance-analyst-assistant:dev
```
