# Finance Analyst Assistant

Finance Analyst Assistant is being built as an AI-assisted finance analyst application. The current foundation proves the **Earnings-call Summariser Agent** contract: a user can ask for an earnings-call summary using natural language, structured fields, or both, and the backend returns a clean JSON-card response suitable for fund-manager review.

The project follows the repository layout agreed in `AGENTS.md`:

```text
server/    FastAPI backend, agent runtime, business logic, validation, API routes
web/       Vite + React frontend UI and API client calls
database/  Future database migrations, schema definitions, seeds, and persistence setup
config/    Centralized runtime configuration and environment parsing
utils/     Pure stateless shared helpers
```

`GRILL.md` is the source of truth for product decisions, domain rules, schemas, and approved vertical slices. Read it before changing business logic.

## What is implemented now

- FastAPI backend foundation.
- `GET /health` endpoint.
- `POST /api/agents/earnings-call-summariser` endpoint that calls the earnings-call summariser specialist directly.
- `POST /api/assistant/query` common assistant endpoint that accepts only `{ "query": "..." }`, enters through the orchestrator, uses tools, and routes to the right specialist agent.
- Natural-language request support.
- Structured request support.
- Mixed natural-language + structured request support.
- Request normalization into a canonical earnings-call summariser request.
- Conflict validation for mismatched natural-language and structured inputs.
- `ModelProvider` abstraction with Gemini as the first real implementation.
- Gemini integration through LangChain structured output.
- Response envelope containing `request_id`, `status`, `normalized_request`, `cards`, `missing_transcripts`, `warnings`, and `provider_trace`.
- Minimal Vite + React UI for submitting requests and viewing JSON output.
- No database persistence yet.
- Alpha Vantage transcript provider boundary and preview endpoint are added.
- No AWS AgentCore deployment packaging yet.

## Immediate setup after downloading the build

### 1. Install required tools

Install these locally:

- Python `3.11+`
- `uv` for Python dependency management
- Node.js `20+` recommended
- `pnpm` for frontend dependency management

If `uv` or `pnpm` are unavailable, temporary fallback commands are noted below, but the project preference is `uv` + `pnpm`.

### 2. Create local environment file

Copy the example environment file:

```bash
cp .env.example .env
```

Gemini and Alpha Vantage keys are required for the real provider flow. FMP is still used for ticker lookup. Keep secrets out of git.

Relevant variables:

```env
# Application
APP_ENV=development
APP_NAME=FinanceAnalystAssistant
API_CORS_ORIGINS=http://localhost:5173

# Active provider keywords
MODEL_PROVIDER=gemini
TRANSCRIPT_PROVIDER=alpha_vantage

# Gemini model provider
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL_ID=gemini-1.5-flash

# Groq-compatible model provider, reserved for later provider support
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL_ID=openai/gpt-oss-120b
GROQ_OPENAI_BASE_URL=https://api.groq.com/openai/v1

# Financial/transcript data providers
ALPHA_VANTAGE_API_KEY=your-alpha-vantage-api-key
FINANCIAL_MODELING_PREP_API_KEY=your-fmp-api-key

# Search/research tooling, reserved for later agent tools
TAVILY_API_KEY=your-tavily-api-key

# LangSmith tracing, reserved for LangChain observability
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=finance-analyst-assistant
LANGSMITH_API_KEY=your-langsmith-api-key

# Hugging Face/local-model tooling, reserved for later provider support
HF_TOKEN=your-huggingface-token
```

Provider keyword rules:

- `MODEL_PROVIDER=gemini` means Gemini is the active model provider.
- `TRANSCRIPT_PROVIDER=alpha_vantage` means Alpha Vantage is the active transcript provider.
- Use lowercase provider IDs such as `gemini`, `alpha_vantage`, and `fmp`.
- Do not write `FMB`; the old provider abbreviation is `fmp` for Financial Modeling Prep, but Alpha Vantage is active now.

### 3. Install backend dependencies

```bash
cd server
uv sync --extra dev
```

Fallback if `uv` is not installed:

```bash
cd server
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

### 4. Install frontend dependencies

```bash
cd web
pnpm install
```

Fallback if `pnpm` is not installed:

```bash
cd web
npm install
```

## Running the application

### Start the backend

From `server/`:

```bash
uv run uvicorn app.main:app --reload
```

Fallback with an activated virtual environment:

```bash
uvicorn app.main:app --reload
```

The backend runs at:

```text
http://localhost:5101
```

Health check:

```text
http://localhost:5101/health
```

### Start the frontend

From `web/`:

```bash
pnpm dev
```

The frontend runs at:

```text
http://localhost:5173
```

If the API is not running on `http://localhost:5101`, set:

```env
VITE_API_BASE_URL=http://localhost:5101
```

## How to use the Earnings-call Summariser UI

1. Start the backend.
2. Start the frontend.
3. Open `http://localhost:5173`.
4. Enter a natural-language request, for example:

```text
Summarise Apple's 2025 Q4 earnings call
```

5. Optionally fill structured fields:
   - company name
   - ticker
   - period type
   - fiscal year
   - fiscal quarter
6. Submit the form.
7. Review the JSON response.

The earnings-call summariser endpoint calls the specialist runtime directly. The common assistant query endpoint accepts only a plain chat query, enters through the orchestrator first, and then routes to the earnings-call specialist when the query is clear enough.

## API usage examples

### Common assistant query

Use this when the user is typing into the general chat/query space. This endpoint accepts only a plain query:

```bash
curl -X POST http://localhost:5101/api/assistant/query \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "Summarise Apple 2025 Q4 earnings call"
  }'
```

If important details are missing, it returns `status=needs_clarification` with a `follow_up_question`.

### Direct earnings-call specialist request

Use this when the caller already knows it wants the earnings-call summariser:

```bash
curl -X POST http://localhost:5101/api/agents/earnings-call-summariser \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "Summarise Apple 2025 Q4 earnings call"
  }'
```

### Structured request

```bash
curl -X POST http://localhost:5101/api/agents/earnings-call-summariser \
  -H 'Content-Type: application/json' \
  -d '{
    "company_name": "Apple",
    "ticker": "AAPL",
    "period": {
      "type": "specific_quarter",
      "fiscal_year": 2025,
      "fiscal_quarter": "Q4"
    }
  }'
```

### Mixed request

```bash
curl -X POST http://localhost:5101/api/agents/earnings-call-summariser \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "Summarise Apple Q4 2025 earnings call",
    "company_name": "Apple",
    "ticker": "AAPL",
    "period": {
      "type": "specific_quarter",
      "fiscal_year": 2025,
      "fiscal_quarter": "Q4"
    }
  }'
```

## Build and validation commands

### Backend tests

Tests do not call Gemini or any live model API. Provider replacements used by tests are test-only doubles inside `server/tests/`, not runtime provider keywords.

From `server/`:

```bash
uv run pytest
```

Fallback with an activated virtual environment:

```bash
pytest
```

### Frontend production build

From `web/`:

```bash
pnpm build
```

Fallback:

```bash
npm run build
```

## Current limitations

- Long-transcript chunk/merge is not implemented yet.
- AWS AgentCore runtime packaging is not implemented yet.
- Database persistence is intentionally not implemented for this slice.
- Real output depends on Alpha Vantage transcript availability and the configured model provider.

## Next planned vertical slice

The next recommended slice is **Long transcript chunk/merge + evaluator**:

1. Split large transcripts into chunks.
2. Generate partial structured summaries.
3. Merge partial summaries.
4. Generate the final JSON card.
5. Add simple evaluator checks for schema/evidence quality.
6. Add long transcript chunking/evaluator after the first real model card works.
