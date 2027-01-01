# GRILL.md — Finance Analyst Assistant Foundation Decisions

This document is the source of truth for agreed product, architecture, domain, and implementation-slice decisions. No feature implementation should begin until the relevant decisions here are approved.

## 1. Product Direction

Project/product name: **Finance Analyst Assistant**. The repository folder may still appear as `FinanceHelpDesk`, but the agreed product name is **Finance Analyst Assistant**.

Finance Analyst Assistant starts as a **finance analyst assistant**, not a ticketing/helpdesk-first product.

The first capability is an **Earnings-call Summariser Agent**:

> Turns one or more long earnings-call transcripts into clean structured JSON cards for fund managers.

The agent may be invoked directly by an end-user question through an orchestrator agent, or indirectly as a helper tool for future agents such as HOLD / SELL / BUY analysis agents.

## 2. Repository Layout

Use the strict project layout from `AGENTS.md`:

- `server/` — Python backend, business logic, agents, domain services, request validation, HTTP API routes.
- `web/` — Vite + React + TypeScript frontend.
- `database/` — database connection setup, migrations, schema definitions, seed scripts, and future persistence/vector-store setup.
- `config/` — centralized environment parsing, validation, and runtime configuration.
- `utils/` — pure, stateless shared utilities only.

## 3. Agreed Technology Stack

- Backend: **Python + FastAPI**.
- Frontend: **Vite + React + TypeScript**.
- API style: **REST**.
- Agent framework: **LangChain**.
- Do not use Strands for implementation.
- First real model provider target: **Gemini via API key**.
- Active provider keyword for Gemini: `MODEL_PROVIDER=gemini`.
- Recommended Gemini model ID for the current environment template: `GEMINI_MODEL_ID=gemini-1.5-flash`.
- Model access must be abstracted behind a **ModelProvider** boundary.
- Future providers may include Groq-compatible OpenAI endpoints, OpenAI, Anthropic, local/custom endpoints, Hugging Face/local tooling, or user-provided providers.
- Web package tooling: **pnpm**.
- Python package tooling: **uv**.
- Persistence target when needed: **PostgreSQL**.
- Vector store target when needed: likely ChromaDB or another vector system under `database/`, but not required for the first stateless summariser slice.

## 4. AWS Direction

Architecture should be **AWS AgentCore-first from day one**, but not Bedrock-first.

Agreed boundary:

- Define agent invocation contracts early.
- Keep the earnings-call summariser workflow callable from both FastAPI and a future AWS AgentCore runtime adapter.
- Do not couple the domain logic to FastAPI handlers.
- Do not require Amazon Bedrock for the first implementation.
- AWS packaging, IAM, CloudWatch, and deployment mechanics may be implemented later, but the runtime contract should not block that future path.

## 5. First Agent: Earnings-call Summariser

### 5.1 Purpose

The agent receives a user request about earnings-call periods, resolves the correct company/ticker/year/quarter targets, fetches one or more transcripts using free or developer-available finance tools, and returns a list of structured JSON cards.

### 5.2 Example User Requests

Supported intent examples:

- “Latest earnings call of this fiscal year.”
- “This year all earnings calls.”
- “Earnings calls for 2024.”
- “Earnings calls for 2000.”
- “Earnings call for 2025-Q4.”
- “Earnings call for 2023-Q1.”

### 5.3 Required Tool Capabilities

The agent needs tools/services for:

1. **Company name to ticker resolution**
   - Example: “Apple” → `AAPL`.

2. **Transcript retrieval by ticker, year, and quarter**
   - Example: `AAPL`, `2025`, `Q4` → transcript text + metadata.

3. **Date expression resolution**
   - Convert phrases such as “current year” into a concrete year.
   - Use runtime clock/calendar from configuration, not a hardcoded value.

4. **Quarter expression resolution**
   - Convert phrases such as “latest quarter” or “last quarter” into concrete fiscal quarter(s) for the given company.
   - This may require company-specific fiscal calendar awareness.

5. **Transcript target expansion**
   - Convert one user request into one or more transcript targets.
   - Example: “this year all earnings calls” → `[2026-Q1, 2026-Q2, 2026-Q3]` if those calls exist for the selected company.

### 5.4 Available Development API Keys / Sources

Development may use free or developer-available sources such as:

- Financial Modeling Prep API key.
- Alpha Vantage API key.
- yfinance-related tooling if applicable.

Decision: use **Alpha Vantage** as the active transcript provider because FMP transcript access is not available on the current free setup. Active provider keyword: `TRANSCRIPT_PROVIDER=alpha_vantage`. Keep FMP code available for future fallback/paid access, but do not use it as the default transcript provider now. Keep a small `base.py` for shared transcript contracts such as lookup, record, common errors, and provider protocol, because future transcript providers can reuse it. Do not add a mock transcript provider class. The transcript provider is required and should always resolve to a concrete provider; unsupported values should fail clearly. Provider implementations should stay simple: no unnecessary constructor parameters for API keys/base URLs; Alpha Vantage, FMP, and Gemini providers should read directly from `settings` and use direct provider base URLs/constants.

Decision update: use **yfinance** as the default ticker resolver and period resolver. Active provider keywords: `TICKER_PROVIDER=yfinance` and `PERIOD_PROVIDER=yfinance`. If a trusted ticker is already provided by the UI/orchestrator/Yellamora flow, skip ticker lookup and proceed with that ticker to avoid unnecessary finance-data calls. Use yfinance fiscal metadata and completed quarterly financial columns to resolve `latest`, `latest_in_fiscal_year`, `all_in_fiscal_year`, and `specific_year` into concrete completed transcript targets before calling the transcript provider. Do not use yfinance as a transcript provider because the current workflow still needs full transcript text from the configured transcript provider.

## 6. Output Contract

The response should be a **list of JSON cards**, because a single user request may resolve to multiple quarters.

Preferred card shape is the “fund-manager card”:

```json
[
  {
    "company": "Example Corp",
    "ticker": "EXM",
    "period": {
      "fiscal_year": 2025,
      "fiscal_quarter": "Q4"
    },
    "headline": "Short decision-useful headline",
    "executive_summary": "Concise summary for fund managers.",
    "business_performance": [],
    "financial_highlights": [],
    "guidance": [],
    "risks_and_headwinds": [],
    "opportunities": [],
    "management_tone": {
      "label": "positive|neutral|negative|mixed",
      "rationale": "Why this tone was assigned."
    },
    "analyst_questions": [],
    "fund_manager_takeaways": [],
    "red_flags": [],
    "confidence": {
      "label": "high|medium|low",
      "rationale": "Why this confidence level was assigned."
    },
    "evidence": []
  }
]
```

Structured response schemas should be used wherever the chosen model/provider supports them. Avoid relying only on prompt text for JSON formatting.

Array sections such as `business_performance`, `financial_highlights`, `guidance`, `risks_and_headwinds`, `opportunities`, `analyst_questions`, `fund_manager_takeaways`, and `red_flags` should use structured bullet objects, not plain strings, so each point can reference supporting evidence.

Example structured bullet:

```json
{
  "title": "Cloud revenue acceleration",
  "detail": "Management said cloud revenue growth accelerated versus the prior quarter.",
  "evidence_refs": ["ev_001"]
}
```

The API should return an envelope containing `cards` as a list, plus status metadata such as `success`, `partial_success`, missing transcripts, warnings, and provider trace information. The inner `cards` list remains the canonical summariser output.

## 7. Evidence Requirement

Use structured evidence objects for major claims.

Recommended evidence shape:

```json
{
  "claim": "Management raised full-year revenue guidance.",
  "evidence_quote": "We now expect full-year revenue growth of...",
  "speaker": "CFO",
  "approx_location": "Prepared remarks / Q&A / chunk 3"
}
```

Exact token offsets are not required in the first implementation.

## 8. Live Price Agent

Decision: add a **Live Price Agent** as a separate specialist agent and expose it through both a direct API and the common orchestrator.

Purpose:

- Receive an already-known ticker symbol.
- Fetch the latest available stock price using **yfinance**.
- Return a short formatted user-facing message plus structured JSON.
- Do not resolve company names inside the live price agent. When the user asks through the orchestrator with a company name, the orchestrator must first call the ticker resolver and pass the resolved ticker to the live price tool.

Direct invocation rule:

- The direct live price UI/API accepts explicit fields from the user, especially `ticker` and optionally `company_name` for display precision.
- The live price agent itself treats ticker as required.

Preferred structured result shape:

```json
{
  "company": "Apple Inc.",
  "ticker": "AAPL",
  "price": {
    "value": 195.64,
    "currency": "USD",
    "as_of": "2026-01-16T10:30:00+00:00"
  },
  "market": {
    "exchange": "NASDAQ",
    "market_state": "regular"
  },
  "source": "yfinance"
}
```

Failure behavior:

- Invalid or unpriceable ticker returns `needs_clarification` with the message: `Need more clarification on the ticker. It is invalid. Need more clarification on that.`
- Orchestrator calls should use the existing ticker tool before invoking live price when the user gives a company name.

Flow:

```mermaid
flowchart TD
  U[User asks for latest price] --> O[Orchestrator]
  O -->|Company name present| T[resolve_ticker]
  T --> LP[run_live_price]
  O -->|Ticker already known| LP
  UI[Direct live price UI] --> LP
  LP --> YF[yfinance latest price]
  YF --> R[Formatted message + structured JSON]
```

## 9. Ratio Retriever Agent and Ratio Tool

Decision: add a **Ratio Retriever Agent** as a separate specialist agent and expose it through both a direct API and the common orchestrator through a reusable **ratio_tool**.

Purpose:

- Receive an already-known ticker symbol.
- Fetch the latest available **annual** company ratios using **yfinance** only. Alpha Vantage and Financial Modeling Prep ratio providers are removed from this feature to keep the ratio code simple and avoid unauthorized-key failures.
- Return a short formatted user-facing message plus structured JSON.
- Do not resolve company names inside the ratio retriever agent. When the user asks through the orchestrator with a company name, the orchestrator must first call the ticker resolver and pass the resolved ticker to `ratio_tool`.

Direct invocation rule:

- The direct ratio retriever UI/API accepts explicit fields from the user, especially `ticker` and optionally `company_name` for display precision.
- The ratio retriever agent itself treats ticker as required.
- The first slice returns only the latest available annual ratio set; no multi-year output yet.

Preferred structured result shape:

```json
{
  "company": "Apple Inc.",
  "ticker": "AAPL",
  "period": {
    "type": "annual",
    "fiscal_year": 2025,
    "date": "2025-09-27"
  },
  "ratios": {
    "profitability": {
      "gross_margin": 0.466,
      "operating_margin": 0.310,
      "net_profit_margin": 0.244,
      "return_on_assets": 0.275,
      "return_on_equity": 1.365
    },
    "valuation": {
      "price_to_earnings": 32.4,
      "price_to_book": 47.2,
      "price_to_cash_flow": 28.1,
      "ev_to_ebitda": 24.7,
      "ev_to_sales": 7.8
    },
    "liquidity": {
      "current_ratio": 0.87,
      "quick_ratio": 0.83,
      "cash_ratio": 0.20,
      "working_capital": -17420000000
    }
  },
  "source": "yfinance"
}
```

Ratio groups:

- Profitability: gross margin, operating margin, net profit margin, return on assets, return on equity.
- Valuation: price to earnings, price to book, price to cash flow, EV to EBITDA, EV to sales.
- Liquidity: current ratio, quick ratio, cash ratio, working capital.

Failure behavior:

- Invalid or unavailable ticker returns `needs_clarification` with the message: `Need more clarification on the ticker. It is invalid. Need more clarification on that.`
- yfinance lookup failures return `error` with a clear message.
- Orchestrator calls should use the existing ticker tool before invoking `ratio_tool` when the user gives a company name.

Tool modularity decision:

- Reusable tool wrappers belong under `server/app/tools/` instead of inside specialist agent folders.
- Specialist runtime logic remains under `server/app/agents/`.
- The orchestrator calls reusable tools from `server/app/tools/`.

Flow:

```mermaid
flowchart TD
  U[User asks for ratios] --> O[Orchestrator]
  O -->|Company name present| T[resolve_ticker]
  T --> RT[ratio_tool]
  O -->|Ticker already known| RT
  UI[Direct ratio retriever UI] --> RRA[Ratio Retriever Agent]
  RT --> RRA
  RRA --> YF[yfinance latest annual ratios]
  YF --> R[Formatted message + structured JSON]
```

## 10. Top-level Orchestrator Agent

Decision: the common assistant/chat entrypoint must use a top-level **LangChain tool-calling Orchestrator Agent**.

Purpose:

- `POST /api/assistant/query` accepts only a plain user query, shaped as `{ "query": "..." }`.
- The common assistant endpoint enters the orchestrator runtime.
- The direct earnings-call specialist endpoint remains direct and calls `EarningsCallSummariserAgentRuntime`.
- The orchestrator model receives tools and decides which tool to call next.
- Current orchestrator tools are:
  - `resolve_ticker`: resolves company name into a deterministic ticker.
  - `resolve_earnings_call_period`: resolves latest/year/quarter requests into transcript targets.
  - `run_earnings_call_summariser`: invokes the specialist earnings-call runtime.
- The LLM may extract company name and period from chat, but ticker selection must come from the ticker resolver tool, not from trusting the LLM ticker.
- If the model does not call a tool, return its plain message to the user. This may be a follow-up question.
- If the model calls a tool, append the assistant tool-call message to the conversation, execute the requested tool, append each tool result message to the same conversation history, and continue until the model returns a final message or the max tool-call loop is reached.
- Tool execution must be cached per assistant request. If Gemini repeats the same tool call with the same payload, return the cached result instead of calling external providers again. This prevents duplicate ticker/finance API calls.
- The common assistant response may wrap the specialist response under `earnings_call_response` when the earnings-call tool was used.

Simple flow:

```mermaid
flowchart TD
  U[Plain user query] --> Orch[Orchestrator Runtime]
  Orch --> M[Gemini via ModelProvider]
  Orch --> Tools[LangChain tools]
  M -->|Plain message| UserMsg[Return message / follow-up]
  M -->|Tool call| ToolExec[Execute requested tool]
  ToolExec --> ToolResult[Tool result message]
  ToolResult --> M
  Tools --> Ticker[resolve_ticker]
  Tools --> Period[resolve_earnings_call_period]
  Tools --> ECS[run_earnings_call_summariser]
  ECS --> AV[Alpha Vantage transcript]
  ECS --> Card[Fund-manager JSON cards]
```

Implementation rule: keep this layer small. Do not pass unused constructor parameters. Production uses real configured providers. Test-only doubles may exist only in tests and must be clearly named as test-only. Agent prompts must live with the owning agent. The model provider exposes shared structured invocation and tool-chat invocation; agents prepare prompts/tools and call those shared functions.

UI rule: chat responses should appear in a minimized compact view by default after a request completes. Users can expand the chat response or open the result slider for full details.

## 10. Long Transcript Strategy

The earnings-call summariser has two internal card-generation flows:

1. **Normal flow** for small and medium transcripts.
   - Use the full transcript directly.
   - Run one final structured model call.
   - Return the fund-manager JSON card.

2. **Long-transcript flow** for very large transcripts.
   - Keep this flow isolated inside `server/app/agents/earnings_call_summariser/long_transcript/`.
   - Split the transcript into chunks.
   - Summarise each chunk into structured partial summaries.
   - Merge partial summaries.
   - Run a final structured model call to produce the fund-manager JSON card.

Decision: proceed with **Option C — map-reduce with evaluator gate** as the target long-transcript architecture. The pipeline is: chunk transcript → summarize chunks into structured partial summaries → merge partial summaries → run final JSON-card generation → validate schema → run evaluator checks for unsupported claims, missing major themes, malformed evidence, and confidence issues. The first implementation may keep evaluator checks simple, but the contract should leave room for stricter gates.

## 11. Persistence Decision

Current preference: **do not store anything for this first agent slice**.

The initial agent may be stateless:

- Request in.
- Resolve targets.
- Fetch transcript(s).
- Run summarization.
- Return JSON list.

Persistence, audit logs, saved reports, transcript retention, and draft/final review workflows may be added later when required.

Important future note: if transcripts or intermediate summaries are stored later, retention/redaction controls must be designed because transcripts may be licensed or sensitive.

## 12. Review State Decision

When persistence/reporting is introduced later, use a lightweight review lifecycle:

```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Final: analyst marks final
  Draft --> Rejected: analyst rejects
  Rejected --> Draft: rerun or revise
  Final --> Archived
```

For the first stateless agent slice, this lifecycle may only be documented, not implemented.

## 13. Architecture Diagram

```mermaid
flowchart TD
  User[End user or future analyst agent] --> Orch[Orchestrator agent]
  Orch --> ECS[Earnings-call Summariser Agent]

  ECS --> Intent[Parse intent and requested period]
  Intent --> TickerTool[Company name to ticker tool]
  Intent --> DateTool[Year/date expression resolver]
  Intent --> QuarterTool[Quarter resolver]
  TickerTool --> YFTicker[yfinance ticker resolver]
  DateTool --> YFPeriod[yfinance period resolver]
  QuarterTool --> YFPeriod
  YFTicker --> Targets[Transcript targets]
  YFPeriod --> Targets

  Targets --> TranscriptProvider[Transcript provider abstraction]
  TranscriptProvider --> AV[Alpha Vantage - active implementation]
  TranscriptProvider -. future .-> FMP[Financial Modeling Prep]

  TranscriptProvider --> Transcript[One or more transcripts]
  Transcript --> SizeCheck{Large transcript?}
  SizeCheck -->|No| NormalFlow[Normal flow: direct final structured summarisation]
  SizeCheck -->|Yes| LongFlow[Long-transcript flow folder]
  LongFlow --> Chunk[Chunk transcript]
  Chunk --> PartialLLM[Chunk-level partial summaries]
  PartialLLM --> Merge[Merge partial summaries]
  Merge --> FinalLLM[Final structured summarisation]
  NormalFlow --> FinalLLM

  FinalLLM --> ModelProvider[ModelProvider abstraction]
  ModelProvider --> Gemini[Gemini via API key]
  ModelProvider -. future .-> OpenAI[OpenAI]
  ModelProvider -. future .-> Custom[Custom/user provider]

  FinalLLM --> SchemaValidate[Response schema validation]
  SchemaValidate --> Cards[List of fund-manager JSON cards]

  FastAPI[Direct earnings-call API] --> ECS
  AssistantAPI[Common assistant query API] --> Orch
  AgentCore[AWS AgentCore adapter future/runtime] --> Orch
```

## 13. Proposed Reviewable Vertical Slices

Approved direction: **hybrid sequence**, with AWS runtime constraints considered early.

### Slice 1 — Foundation skeleton

- `server/`: FastAPI app, health endpoint, configuration loading.
- `web/`: Vite React shell, health check display.
- `database/`: placeholder migration baseline only if needed.
- `config/`: environment schema.
- `utils/`: only pure helpers if required.

### Slice 2 — AWS/Agent runtime contract + summariser domain contracts

- Define `EarningsCallSummarizer` invocation contract.
- Define request/response schemas.
- Define JSON card schema.
- Keep contract callable from FastAPI and future AWS AgentCore adapter.
- No real LLM required yet.

### Slice 3 — Earnings-call summariser mock flow

- Parse request into transcript targets.
- Return deterministic mocked list of fund-manager JSON cards.
- Add tests for schema validation and multi-quarter response shape.

### Slice 4 — Transcript provider abstraction and transcript preview implementation

- Add provider boundary for transcript retrieval.
- Use Alpha Vantage as the active concrete transcript provider.
- Keep FMP available for future fallback/paid access.
- Transcript preview was useful during provider testing, but is removed now because the normal summariser flow fetches real transcripts.
- Return missing transcript details without persistence.
- Keep provider testing inside the main orchestrator-to-summariser flow.

### Slice 5 — LangChain + Gemini provider

- Add `ModelProvider` abstraction.
- Add Gemini implementation through LangChain.
- Use structured output/schema validation wherever possible.
- Runtime configuration must only expose real provider keywords such as `MODEL_PROVIDER=gemini`.
- Tests must not call Gemini directly. If a provider replacement is needed for tests, keep it inside test files only and clearly name it as a test-only double.
- Normal summariser endpoint should fetch transcripts and generate real cards through the configured model provider.

### Slice 6 — Long transcript chunk-and-merge

Approved now. Leave the Orchestrator unchanged until the final phase.

- Keep small and medium transcripts in the direct-card flow using the existing descriptive `card_generator.py` name.
- Keep long transcript chunking in `server/app/agents/earnings_call_summariser/long_transcript/` using descriptive names such as `card_generator.py` and `chunking.py`; avoid generic names like `normal_flow.py` or `flow.py`.
- Add a partial summary schema for chunk-level model output.
- For short transcripts, generate the final card directly.
- For long transcripts, chunk transcript → generate partial summaries → merge into final card generation.
- Add lightweight evaluator checks after schema validation.
- Preserve evidence quotes and approximate locations where available.
- Keep implementation simple and do not add persistence yet.

### Later Slices — Persistence, review, audit, and UI depth

- Store requests, cards, transcripts, chunks, partial summaries, and audit events only when required.
- Add draft/final review lifecycle.
- Add card list/detail UI.
- Add evaluator gates for unsupported claims and schema failures.

## 14. Slice 1 + Slice 2 Approval

Approved implementation scope: **Slice 1 + Slice 2 together**.

### Slice 1 + 2 Goals

- Establish FastAPI backend foundation.
- Establish Vite + React frontend foundation.
- Add an AWS AgentCore-ready runtime boundary for the earnings-call summariser.
- Add strict request/response schemas.
- Support natural-language input, structured input, and mixed input.
- Normalize every accepted request into a canonical internal request before agent execution.
- Initial contract tests may use injected fake providers; runtime configuration should use real provider keywords.
- Do not persist requests, transcripts, cards, or audit events yet.

### User-facing input decision

The direct earnings-call endpoint accepts both:

1. Natural-language user queries.
2. Optional structured fields for company, ticker, and period.

Natural language is user-friendly. Structured fields are reliability hooks for UI forms, tests, future orchestrators, and other agents.

Canonical form means the one standard internal shape used by the specialist runtime after input cleanup. It keeps the original query for traceability, stores the resolved company/ticker/period, and expands that period into transcript targets. `transcript_targets` is a list because one request can still mean multiple transcript lookups, for example “all earnings calls in 2024” expands to Q1, Q2, Q3, and Q4 for the same ticker.

If natural language and structured fields conflict, the first implementation should return a validation error rather than silently choosing one.

### Transcript-provider decision

Use **Alpha Vantage** for transcript integration now. Keep the code simple with `base.py`, `factory.py`, and `alpha_vantage.py`. Keep `base.py` for shared contracts, keep `fmp.py` for future fallback/paid access, but do not add a mock transcript provider. The factory must always return a concrete provider or raise a clear unsupported-provider error.

### Long-transcript decision

Target architecture remains **map-reduce with evaluator gate**. Slice 1 + 2 only define contracts and mock behavior; long-transcript chunking and evaluator gates are implemented later.

### Frontend decision

Include a minimal web UI in the first implementation:

- natural-language query input
- optional structured fields
- submit button
- JSON response viewer

Latest UI decision: the right-hand result area should behave like a collapsible slider/drawer. It stays hidden when there is no result, opens for successful responses, and also opens for error responses. Details should be shown in one continuous view, not tabs. Error details should also render inside the slider. The drawer must also provide an expand control: normal mode stays as the right-hand slider, and expanded mode becomes a full-page overlay above the chat so long technical/news content can be reviewed without the narrow RHS constraint. The expanded overlay should include a clear collapse/normal-view control and should not push the chat layout sideways while expanded. The visual aesthetic should match the Trading Desk Dark reference, but sizing should stay compact like the earlier usable version: smaller sidebar, smaller text, smaller chat spacing, no oversized 100% zoom layout, and no horizontal overflow.
- errors/warnings display

### Response decision

Return an envelope with `cards` as a list, plus status, warnings, missing transcripts, provider trace, and normalized request details where useful for debugging the first slice.

## 15. Slice 4 Approval — Transcript Provider Preview

Approved implementation scope: add the first real transcript provider boundary without real LLM summarisation.

- Use `TRANSCRIPT_PROVIDER=alpha_vantage` for Alpha Vantage transcript fetching.
- Keep transcript provider code simple under `server/app/providers/transcript/`: `base.py` contains shared contracts, `factory.py` selects the provider, `alpha_vantage.py` contains the active Alpha Vantage provider, and `fmp.py` is kept for future fallback/paid access.
- Add Alpha Vantage transcript fetch by ticker, fiscal year, and fiscal quarter.
- Do not keep a separate transcript-preview API path now that Alpha Vantage is verified.
- All user/API calls must enter through the top-level orchestrator runtime, which then routes to the specialist agent runtime.
- Do not store transcripts or cards yet.
- If a transcript is missing, return `missing_transcripts` and `partial_success`/`error` instead of silently substituting another quarter.
- Next slice after this: Gemini/LangChain `ModelProvider` for real JSON-card generation.

## 16. Slice 5 Approval — LangChain + Gemini Model Provider

Approved implementation scope: connect transcript fetching to card generation through a simple `ModelProvider` boundary.

- Add `server/app/providers/model/base.py`, `factory.py`, and `gemini.py`.
- Use `MODEL_PROVIDER=gemini` for Gemini summarisation.
- Do not add a `mock` model provider keyword. Runtime configuration must always resolve to a real provider.
- Gemini provider reads `GEMINI_API_KEY` and `GEMINI_MODEL_ID` directly from centralized settings; do not pass these through the provider constructor.
- FMP ticker resolver reads `FINANCIAL_MODELING_PREP_API_KEY` directly from centralized settings; do not pass it through the resolver constructor.
- Tests must not call Gemini directly. Test-only doubles may be injected inside test files only, with names/comments that clearly mark them as testing code.
- Use LangChain Gemini structured output with the `FundManagerCard` schema.
- The normal summariser endpoint now fetches transcripts from the configured transcript provider and generates cards using the configured model provider.
- Do not add persistence yet.
- Keep implementation simple; chunk/merge and evaluator gates are the next slice.

## 17. Slice 6 Approval — LLM-backed Orchestrator Agent

Approved implementation scope: add a small top-level orchestrator step for the general assistant query flow.

- Add an Orchestrator Agent inside `server/` for the common assistant entrypoint.
- Keep the specialist earnings-call endpoint direct: `/api/agents/earnings-call-summariser` calls `EarningsCallSummariserAgentRuntime` directly.
- Add a common user-query endpoint: `/api/assistant/query` calls `FinanceAssistantOrchestratorRuntime` first.
- The orchestrator uses the configured `ModelProvider` to extract only currently needed fields: target agent, company name, period type, fiscal year, and fiscal quarter.
- The orchestrator must call tools for deterministic work: ticker resolver tool first, then specialist agent tool.
- Route only to `earnings_call_summariser` now; future routing can add news reader, ratio retriever, and BUY/HOLD/SELL analyser agents.
- Do not add many unused parameters now.
- Remove the transcript-preview endpoint; transcript fetching is validated through the normal assistant query or direct summariser flow.
- Keep production providers real: Alpha Vantage transcript, yfinance ticker/period, and Gemini model provider.
- Test-only doubles may be injected in tests only and must be clearly named as test-only.
- Preserve structured input support for UI/forms/other agents.
- Preserve conflict errors when the orchestrator result and structured fields disagree.

## 18. AWS AgentCore Deployment Foundation

Status: **blocked for live AWS runtime creation** until AWS enables at least one AgentCore runtime quota for the account. Local Docker packaging, ECR image push, Secrets Manager setup, and IAM preparation are completed/usable. Do not spend more implementation time on AgentCore runtime creation until AWS responds.

Approved implementation scope: prepare local deployment files for the first AWS AgentCore dev deployment.

Target environment:

- AWS account: `465273937288`.
- AWS region: `us-west-2`.
- Deployment/application name: `finance-analyst-assistant`.
- Stage: `dev`.
- Runtime packaging: Docker image built from `server/Dockerfile` using the repository root as the Docker build context.
- Runtime port: `8080`.
- Health endpoint: `/health`.

Deployment decisions:

- Keep secrets out of Git and Docker images.
- Store deployed runtime secrets in AWS Secrets Manager under `/finance-analyst-assistant/dev/app-env`.
- Required runtime secrets/config include `GEMINI_API_KEY`, `ALPHA_VANTAGE_API_KEY`, `MODEL_PROVIDER=gemini`, `TRANSCRIPT_PROVIDER=alpha_vantage`, `TICKER_PROVIDER=yfinance`, and `PERIOD_PROVIDER=yfinance`.
- Do not add a `YFINANCE_API_KEY`; yfinance does not use an API key.
- Prefer no custom VPC for the first dev deployment so outbound calls to Gemini, Alpha Vantage, and Yahoo/yfinance remain simple.
- Add deployment documentation under `docs/deployment/` for manual first deployment and release/versioning discipline.
- Do not duplicate agent business logic for AWS. If AWS AgentCore later requires a handler-style entrypoint, add only a thin adapter that calls the existing orchestrator runtime.

## 19. News Sentiment Agent — Design Review

**Status: Slice 1, Slice 2, Slice 2A, Slice 2B, Slice 2C, and Slice 3 are implemented.**

### Agreed decisions

- Use Python and the existing LangChain-backed Gemini model provider. The agent function accepts a company name and calls the ticker-fetching tool before querying news. The tool owns the **PostgreSQL** cache of successful company-to-ticker mappings. Reuse a mapping for one hour after resolution; refresh expired mappings before reuse. News and sentiment are not cached, and no other tool accesses this cache directly.
- Users may request a news count such as `2`, `5`, `7`, or `10`; validate the count as at least `1` and cap it at `10`. The requested count is the target number of accepted articles, with `10` as the hard maximum.
- Use **hybrid news retrieval** as the default behavior. Round 1 uses **yfinance/Yahoo Finance** because it is free and structured. Round 2 uses **Tavily-backed web search** when Round 1 produces fewer accepted articles than requested. Alpha Vantage `NEWS_SENTIMENT` is not used because it is a premium API call.
- The Tavily provider should start by normalizing raw search results into article candidates. Do not add a second Gemini extraction step in the first web-search slice. Reuse the existing Gemini quality judge after normalization.
- Web-search queries should use trusted-source preference, not a hard allowlist. Prefer credible finance/news sources in the query, such as Reuters, Bloomberg, CNBC, MarketWatch, Yahoo Finance, AP, Financial Times, and The Wall Street Journal, while still allowing Gemini to score credibility.
- Round 1: fetch and evaluate up to the requested count of distinct yfinance articles. If the requested count qualifies, return them without web search.
- Round 2: if fewer than the requested count qualify, fetch more candidate articles through Tavily web search, evaluate up to the requested count of previously unseen articles, and retain the articles accepted in Round 1. Stop at the requested count of accepted articles total or at the end of Round 2; never run a third round.
- Round 2 must skip all articles already seen in Round 1, including rejected ones. Do not reevaluate the first batch. If no new candidates are available, return partial or no-qualified-news results instead of fabricating or padding articles.
- Evaluate quality per article on a `0–1` scale using Gemini. Require a clear match by ticker, company name, or verified alias, and a known publication time within a rolling 48-hour UTC window. Consider publisher credibility in the score, not as a hard allowlist. Accept only candidates that pass the company and freshness requirements and score `>= 0.7`.
- Return **Positive**, **Negative**, or **Neutral** potential market impact for each accepted article and for the accepted set overall, relative to the requested company's stock. Explain the direction briefly using the news as evidence. Keep quality scores separate from impact labels. The existing Gemini article quality judge must produce the per-article market-impact label during the same score-check call; do not make a separate LLM call for impact analysis. Overall impact is aggregated deterministically from accepted article impacts. Impacts are qualitative assessments, not price forecasts or claims about observed price moves.

### Proposed architecture and contracts

Keep one server-side runtime shared by the direct FastAPI endpoint and, in the final slice, the chat orchestrator. Reuse Pydantic contracts, React/TypeScript, and the configured ticker resolver. Do not ask Gemini to guess a ticker. Use `server/` for the runtime and policy, `database/` for persistence, `config/` for settings, and `web/` for presentation.

```mermaid
flowchart TD
    UI[React UI] --> API[FastAPI]
    API -->|Company name| Run[News Sentiment runtime]
    API -->|Chat request| Chat[Orchestrator extracts company name]
    Chat --> Run
    Run --> Tool[Ticker-fetching tool]
    subgraph TickerLookup[Ticker lookup and tool-owned cache]
        Tool --> Cache[Read unexpired ticker mapping]
        Cache --> DB[(PostgreSQL: ticker and expiry)]
        Cache -->|Unexpired match| Ticker[Resolved ticker]
        Cache -->|Missing or expired| Resolver[Ticker lookup provider]
        Resolver -->|Unique match| Save[Store company-name ticker mapping with one-hour expiry]
        Save --> DB
        Save --> Ticker
    end
    Resolver -->|Unresolved or ambiguous| Clarify[Ask for clarification or report lookup failure]
    Ticker --> Count[Validate requested news count, cap at 10]
    Count --> YF[yfinance Yahoo Finance news provider]
    YF --> R1[Round 1: normalize and deduplicate up to requested count]
    R1 --> Judge1[Gemini quality judge]
    Judge1 --> Enough{Accepted count reached?}
    Enough -->|Yes| Evidence{Any accepted articles?}
    Enough -->|No| WS[Tavily web-search news provider]
    WS --> Query[Trusted-source-preferred company and ticker news query]
    Query --> Raw[Raw search results]
    Raw --> Normalize[Normalize to article candidates]
    Normalize --> Dedupe[Skip URLs or titles already seen in Round 1]
    Dedupe --> Judge2[Gemini quality plus impact judge]
    Judge2 --> Evidence
    Evidence -->|Yes| Aggregate[Deterministic overall impact aggregation]
    Evidence -->|No| Empty[Impact unavailable]
    Aggregate --> Result[Return accepted news and run status]
    Empty --> Result
    YF -.-> Failure[Report provider or evaluator failure separately]
    WS -.-> Failure
    Judge1 -.-> Failure
    Judge2 -.-> Failure
    Model[Existing Gemini model provider] -.-> Judge1
    Model -.-> Judge2
```

Updated cache contract: one mapping per normalized company name only. Do not include resolver/provider names in the cache key or schema, because ticker providers should normally return the same ticker for the same company. Persist the resolved ticker, canonical company name when available, source, and UTC resolution/expiry timestamps. Normalize case and whitespace without conflating distinct listings. Set expiry to one hour after successful resolution; cache hits do not extend it. Do not cache failed or ambiguous lookups, and do not query news without a reliable match. Cache ticker mappings only, not articles or sentiment. Because the current PostgreSQL database is newly created, the ticker cache schema should be a clean create-only schema without legacy migration cleanup for `resolver_name`, old constraints, or duplicate rows.

Cache lifecycle update: initialize the ticker cache schema once during FastAPI startup, keep PostgreSQL connections in an application-lifetime async connection pool, and close that pool during shutdown. Runtime cache methods (`get` and `store`) must not call schema initialization or open one-off connections. If the cache is not configured or the pool is unavailable, the ticker-fetching tool should keep its existing fallback behavior and resolve directly without using expired cache data.

Recommended result contract: return the resolved company and ticker, accepted news with sources and quality scores, per-article impact labels and rationales from the same article judge call, an overall impact label aggregated from accepted article impacts, and a status explaining partial or unavailable results. Use provider-supplied headlines and summaries. Treat them as untrusted article data, not model instructions. Include provider trace so each article can show whether it came from `yfinance` or `tavily_web_search`.

### Result behavior and delivery order

**Ticker lookup defaults:** If PostgreSQL is unavailable, call the configured resolver directly without using expired data. If the company name matches multiple listings and the resolver cannot choose reliably, ask for an exchange or explicit ticker rather than guessing.

**Partial results:** The user's requested count is the target, not a minimum, and is capped at ten. If the user requests five articles, Round 1 accepts two articles, and Round 2 accepts one more, return those three, label the result partial, and assess impact using only those three. Do not add rejected articles to make up the count. If the search ran successfully but none passed, return an empty list and say **impact unavailable**, not **Neutral**. Neutral is an assessment of qualifying news; unavailable means there is no qualifying evidence to assess. A provider, ticker lookup, or judge failure is a separate outcome, not a claim that no news qualified.

**Delivery order:** Review hybrid provider behavior in the direct company-name web form before adding chat. First add the Tavily provider in isolation. Next wire it into Round 2. Finally add market impact and route chat requests to the same runtime.

### Reviewable vertical slices

| Slice | Deliverable | Review checks |
| --- | --- | --- |
| 1. Company-name preview and ticker cache | **Approved and implemented. Updated:** the PostgreSQL cache is a direct company-name-to-ticker mapping and does not store or key by resolver/provider name. Direct FastAPI endpoint and web form with clearly labeled sample news. Add the PostgreSQL schema under `database/`; the ticker-fetching tool owns cache reads and writes. Accept a user-requested news count capped at ten for preview output. | Submit `Apple`; verify it resolves to `AAPL`. Request counts like `2`, `5`, `7`, and `10`; verify the preview count matches. Resubmit within one hour and verify no second ticker lookup call. Verify expiry and refresh with a controlled clock, and no news lookup for unresolved companies. |
| 2. Live yfinance news and two-round quality gate | **Approved and implemented with provider update:** Replace sample news with yfinance/Yahoo Finance news and use the existing Gemini provider to judge quality. Show accepted news and full, partial, or no-qualified-news results in the direct view. | Verify that requested-count Round 1 accepts skip the second fetch; fewer than the requested count trigger a new fetch, including when Round 1 returns no candidates. Verify deduplication even for previously rejected articles, the company and freshness checks, the `0.7` threshold, no third round, and separate provider/judge failures. |
| 2A. Tavily web-search news provider | **Approved and implemented:** Add a second `CompanyNewsProvider` implementation backed by Tavily. It builds a company+ticker query with trusted-source preference, fetches raw web-search results, and normalizes them into existing article candidates with title, source/domain, URL, snippet/summary, and published time when available. | Verify missing `TAVILY_API_KEY` is handled clearly. Verify empty results, malformed results, duplicate URLs, source-domain extraction, date parsing, and article normalization. No runtime hybrid behavior yet beyond provider-level tests. |
| 2B. Hybrid Round 2 retrieval | **Approved and implemented:** Make hybrid the default News Sentiment retrieval behavior: Round 1 uses yfinance; if fewer than requested articles pass, Round 2 uses Tavily web search and skips all Round 1 seen URLs/titles. Add provider trace to candidates and accepted articles. | Verify full Round 1 success never calls Tavily. Verify partial or empty Round 1 calls Tavily once. Verify duplicate skipping across providers, no third round, partial/no-qualified-news behavior, and separate yfinance/Tavily/evaluator failures. |
| 2C. Hybrid UI/docs trace polish | **Approved and implemented:** Expose provider trace in the direct UI and docs. Show `Found via: Yahoo Finance` or `Found via: Web search` per article, summarize Round 1/Round 2 execution, show warnings/failure counts, and document `TAVILY_API_KEY` as required when Round 2 is needed. | Verify the UI clearly shows hybrid run status, provider source, accepted/rejected counts, warnings, and failure states without exposing implementation noise to the user. |
| 3. Market impact and chat | **Approved and implemented:** Show per-article and overall Positive, Negative, or Neutral potential impact with supporting article links in the direct view. Route company-news chat requests to the same runtime through `run_news_sentiment`. | Verify that only accepted articles affect the labels, that mixed coverage is explained, and that no qualified news yields impact unavailable rather than Neutral. Verify both entry points return the same result for identical inputs and fixtures. |

Slice 1 implementation approval was granted and completed. Slice 2 implementation approval was granted and later updated to use yfinance/Yahoo Finance news instead of Alpha Vantage news. The unused News-provider `alpha_vantage.py` compatibility alias was removed; Alpha Vantage remains only for transcript providers. Slice 2A implementation approval was granted and completed for an isolated Tavily web-search provider. Slice 2B implementation approval was granted and completed: hybrid retrieval is now the default runtime behavior with yfinance in Round 1 and Tavily in Round 2 when additional accepted articles are needed. Slice 2C implementation approval was granted and completed: the UI/docs now expose hybrid run status, per-article source labels, warnings, and provider trace summary. Slice 3 implementation approval was granted and completed: accepted articles and the overall accepted set now receive qualitative potential market-impact labels, and the orchestrator can route chat news requests to the same runtime. Requirement update: impact must be decided during the existing article quality judge call, with no separate impact-analysis LLM calls; overall impact is now computed deterministically from accepted article impacts.

## 20. Chat vs Result Slider UX

Decision: ordinary orchestrator replies must stay in the chat conversation and must not open the right-hand result slider. The result slider is reserved for complex UI states: specialist-agent input forms, structured specialist results, and error details. Direct specialist agents collect inputs in the right-hand slider form instead of adding specialist fields above the bottom chat composer. If the auto orchestrator asks for missing details for a known specialist intent, the UI may open the matching prefilled slider form while keeping the explanatory assistant message in chat. Completed specialist runs continue to render their structured result in the slider, with the existing full-page overlay option. Normal text replies and clarifications must render as readable chat text only: extract the actual `text` field from Gemini/LangChain text blocks and never show raw provider payloads such as `[{type, text, extras}]`, Python/JSON object string representations, signatures, or response metadata in the chat UI.

News Sentiment UI correction: accepted news cards must not reuse generic bullet styles for internal metadata. The leading status dot should be scoped separately from article meta chips so provider, date, quality, impact, rationale, and source links render as readable card sections in both the right-side slider and full-page overlay.

## 21. Rebalancing Assistant Agent — Design Review

**Status: Slice 1 approved for implementation.**

### User-stated objective

Build a **Rebalancing Assistant Agent** for advisors, fund managers, and analysts. It must behave as an auditable financial analyst with deterministic portfolio math, explicit assumptions, and no silent preference hallucination.

### User-stated source-of-truth behavior

- The user enters the initial portfolio state through the right-hand slider.
- When the user clicks **Update**, those inputs become the session's visible default state in the top section.
- That top section is the user-visible **source of truth** for the session.
- Multi-turn analysis must dynamically rebalance from the original baseline unless the user explicitly changes constraints or baseline inputs.

### User-stated required inputs

The session start input may include:

- exact portfolio valuation
- individual stock holdings
- sector weightings
- wishlists
- hard sector constraints
- macro market flags
- short-term liquidity needs or other operational assumptions

### User-stated analysis requirements

- Perform deterministic math and logical validation against user rules.
- Identify policy breaches.
- Calculate exact percentage deltas that sum strictly to `100%`.
- Propose actionable trade steps with brief rationales.
- Explicitly state operational assumptions, for example treating short-term liquidity needs as capital-preservation buckets.
- Maintain a working memory session in RAM during multi-turn conversation.
- Allow clients to modify constraints or rebalance dynamically without re-inputting the initial state.

### User-stated two-layer memory architecture

- **Primary factual memory:** PostgreSQL stores exact holdings, dollar values, and hard rules. This is the persisted source of truth loaded deterministically at session start.
- **Episodic semantic memory:** ChromaDB stores end-of-session summaries of conversation logic, analytical outcomes, behavioral context, and what worked.
- Later sessions retrieve matching episodic memories for semantic guidance when market regimes resemble prior cases.
- ChromaDB guidance must not override PostgreSQL facts or hard constraints.

### Screenshot interpretation to confirm

The supplied references show two patterns to adapt:

1. **Working-memory rebalancing UI:** A form for sector weights and rules, buttons for applying proposals or client tweaks, a sector bar visualization, and breach checks such as sector cap violation, defensive-sector minimum violation, and total-weight validation.
2. **Episodic-memory flow:** session RAM conversation history is summarized at session end, split into readable document text and clean metadata, stored in ChromaDB, and retrieved in a later session as semantic context.

### Draft architecture to validate

```mermaid
flowchart TD
  User[Advisor / fund manager / analyst] --> RHS[RHS slider: starting portfolio input]
  RHS --> Update[User clicks Update]
  Update --> TopTruth[Top source-of-truth panel: normalized portfolio baseline]
  Update --> API[FastAPI rebalancing session API]

  API --> Validate[Input validation and normalization]
  Validate --> Pg[(PostgreSQL factual source of truth)]
  Pg --> Load[Load session baseline and hard rules]
  Load --> RAM[In-RAM working session memory]

  User --> Chat[Multi-turn chat / rebalance request]
  Chat --> Orchestrator[Finance assistant orchestrator]
  Orchestrator --> EpisodicRetrieve[Retrieve similar episodic lessons]
  EpisodicRetrieve --> Chroma[(ChromaDB episodic memory)]
  Orchestrator --> Engine[Deterministic rebalancing engine]

  RAM --> Engine
  Pg --> Engine
  Chroma -. semantic guidance only .-> Engine

  Engine --> Math[Integer money math + exact percentage reconciliation]
  Math --> Breaches[Policy breach detector]
  Breaches --> Trades[Trade proposal generator]
  Trades --> Assumptions[Explicit operational assumptions]
  Assumptions --> Result[Auditable rebalance result]
  Result --> UI[Slider / top section / chat result]

  Result --> Audit[Audit event log]
  Audit --> Pg

  End[Session end] --> Summary[Summarize conversation + outcomes]
  Summary --> Episode[Clean episodic document + metadata]
  Episode --> Chroma
```

### Draft invariant candidates to validate

- Store money as integer minor units/cents; never as floating-point money.
- Treat portfolio weights as rational/fixed-precision values and reconcile rounding so displayed target weights sum exactly to `100%`.
- Hard constraints are deterministic gates, not model preferences.
- LLM output may explain, summarize, or draft rationales, but must not be the authority for math, portfolio totals, or policy breach status.
- Episodic memory may provide guidance, not facts; PostgreSQL wins on holdings, valuations, rules, and audit state.
- Every recommendation should include inputs used, constraints checked, deltas, trades, rationale, and assumptions.

### Proposed reviewable vertical slices

| Slice | Deliverable | Review checks |
| --- | --- | --- |
| 1. Domain contracts + source-of-truth UI shell | Define portfolio, holding, sector, constraint, wishlist, macro flag, assumption, and rebalance result contracts. Add RHS slider input and top source-of-truth display with no trade generation yet. | Click Update and verify the normalized defaults appear at the top. Validate missing totals, duplicate tickers, invalid percentages, and total weights. |
| 2. Deterministic math engine | Add portfolio totals, current weights, target weights, deltas, strict `100%` reconciliation, and policy-breach detection. | Use fixed fixtures where deltas must sum exactly to `100%`; verify sector cap and defensive minimum breaches match expected values. |
| 3. Rebalance proposal generator | Generate actionable buy/sell/hold trade steps from baseline to target constraints with concise rationales and explicit assumptions. | Verify no proposal violates hard constraints; verify short-term liquidity buckets are excluded or capital-preserved as agreed. |
| 4. PostgreSQL factual persistence + audit log | Persist sessions, baselines, holdings, hard rules, recommendations, and audit events. Load deterministic session state from PostgreSQL. | Reload a session and verify exact holdings/rules match; verify recommendations can be traced to the baseline and constraints used. |
| 5. RAM working memory + multi-turn modifications | Maintain in-memory session state so users can modify constraints, macro flags, or targets without re-entering the baseline. | Ask follow-up rebalance questions and verify changes are applied relative to the original baseline unless baseline is explicitly updated. |
| 6. ChromaDB episodic memory | At session end, summarize conversation logic, outcomes, market regime metadata, and what worked into ChromaDB; retrieve similar episodes for later guidance. | Verify retrieved episodes are labeled as guidance only and cannot override PostgreSQL source-of-truth facts or hard constraints. |
| 7. Orchestrator integration + UI polish | Route chat requests to the rebalancing runtime, render structured results in the existing slider/overlay pattern, and expose audit-friendly details. | Verify ordinary chat stays in chat, structured results use the slider, and all math-heavy outputs are readable and reproducible. |

### Confirmed Slice 1 decisions

- Use the existing Python/FastAPI + React/TypeScript stack.
- First implementation is single-currency only: `USD`.
- Holdings input shape is **precise holding input only**, but the user enters `company_name`, not `ticker`.
- For every holding, `company_name`, `shares`, `price`, `market_value`, and `sector` are required.
- The backend resolves `company_name → ticker` using the existing deterministic ticker resolver/cache boundary. The LLM must not invent tickers for source-of-truth holdings.
- If any company name cannot be resolved confidently, reject the entire baseline with a clear row-level/source company error. Do not accept partial source-of-truth baselines.
- Duplicate detection happens after ticker resolution. If two company-name rows resolve to the same ticker, reject the baseline.
- After **Update**, the UI must show generated tickers automatically: the RHS row displays the resolved ticker, and the top source-of-truth panel/result details show `company / ticker`. Users cannot manually edit tickers; they edit company names and click **Update** again.
- The backend must validate `shares × price = market_value` to the cent and reject mismatches rather than silently correcting them.
- Prices, market values, and sector classifications are user-supplied only in Slice 1.
- Initial hard constraints cover max sector weight, minimum defensive-sector weight, max single-ticker concentration, and liquidity/capital-preservation bucket. Wishlist tickers are soft preferences only.
- The first rebalance mode after Slice 1 will be policy-breach repair plus drift correction; Slice 1 does not generate trades yet.
- Short-term liquidity needs are treated as capital-preservation buckets unless the user instructs otherwise.
- Future trade recommendations should include both dollar amount and share count where possible.
- Memory must be scoped with metadata such as advisor, client, portfolio, session, and market regime; ChromaDB guidance must never override PostgreSQL facts.
- Every analysis response must include concise advisory language: “This is analytical decision support, not autonomous trade execution.”
- The user must fill the right-hand source-of-truth form first. After **Update**, the normalized baseline appears in the top source-of-truth section and only then should rebalancing conversation proceed.
- The broader finance-assistance flow for this capability is deferred to a separate later slice.

### Updated Slice 1 architecture

```mermaid
flowchart TD
  User[User enters company-name holdings in RHS form] --> Update[Click Update source of truth]
  Update --> API[FastAPI rebalancing baseline API]
  API --> ValidateInput[Validate precise holding math and totals]
  ValidateInput --> Resolver[Existing ticker resolver and cache]
  Resolver -->|resolved| Identity[Generated ticker identity]
  Resolver -->|unresolved| Reject[Reject entire baseline]
  Identity --> Dedupe[Detect duplicate resolved tickers]
  Dedupe --> Normalize[Normalize cents, bps, sectors, constraints]
  Normalize --> Top[Top source-of-truth panel]
  Normalize --> RHS[RHS rows show generated ticker]
```

### Slice 1 approval

Approved and implemented: **Domain contracts + source-of-truth UI shell**.

Slice 1 includes precise company-name holding backend contracts, deterministic ticker resolution, deterministic validation, a right-hand baseline form, top source-of-truth display, and conversation gating until a baseline exists. It intentionally excludes PostgreSQL portfolio persistence, ChromaDB, rebalance trade generation, the broader finance-assistance flow, and LLM-driven math.

### Confirmed Slice 2 decisions

Approved for implementation: **Deterministic math engine**.

Slice 2 adds deterministic portfolio diagnosis only. It must not generate trade recommendations yet.

Scope:

- Compute normalized current allocation weights across sectors plus the cash allocation so the current allocation total reconciles exactly to `100%` / `10,000` basis points.
- Preserve target sector weights from the user form, including `Cash` when supplied as a target allocation.
- Compute current-vs-target deltas in basis points and cents. Positive delta means the allocation is under target; negative delta means it is over target.
- Ensure target weights sum exactly to `100%` at validation time and computed deltas sum exactly to `0` basis points.
- Detect hard-constraint breaches deterministically for max sector weight, minimum defensive-sector weight, max single-ticker weight, and liquidity/capital-preservation bucket.
- Return breach diagnostics with rule code, affected subject, current value, threshold, breach amount, and clear message.
- Surface analysis in the existing rebalancing result UI while keeping chat gated until the source-of-truth baseline exists.

Slice 2 exclusions:

- No buy/sell/hold trade proposal generation.
- No PostgreSQL persistence.
- No ChromaDB episodic memory.
- No broader finance-assistance conversation flow.
- No LLM-driven math.

### Updated Slice 2 architecture

```mermaid
flowchart TD
  Baseline[Accepted normalized baseline] --> Alloc[Current allocation reconciliation]
  Alloc --> CurrentTotal[Current weights sum to 100 percent]
  Baseline --> Targets[Validated target sector weights]
  Targets --> TargetTotal[Target weights sum to 100 percent]
  CurrentTotal --> Deltas[Current vs target deltas]
  TargetTotal --> Deltas
  Deltas --> DeltaCheck[Deltas sum to zero bps]
  Baseline --> Rules[Hard constraints]
  Rules --> Breaches[Policy breach detector]
  DeltaCheck --> Analysis[Deterministic diagnosis result]
  Breaches --> Analysis
  Analysis --> UI[Result slider and source-of-truth summary]
```

### Confirmed Slice 3 decisions

Approved for implementation: **Rebalance proposal generator**.

Slice 3 adds deterministic trade proposals after the accepted baseline and Slice 2 diagnosis. The proposal mode is **policy-breach repair plus drift correction**.

Scope:

- Generate buy/sell/hold-style trade steps from the accepted source-of-truth baseline toward the user-supplied target sector weights.
- Treat hard constraints as deterministic gates. If the target allocation itself would violate max sector, minimum defensive sector, or liquidity bucket constraints, block the proposal rather than suggesting invalid trades.
- Generate dollar trade amounts in cents and whole-share estimates when a current holding price is available.
- Show residual cash from whole-share rounding explicitly; the deterministic dollar amount remains the target trade amount.
- Prefer existing holdings in the underweight target sector for buys, with wishlist tickers acting only as a soft tie-breaker when a wished ticker is already present in the accepted holdings.
- If a target sector is underweight but no existing holding/instrument exists in that sector, return a sector-level buy instruction requiring advisor instrument selection rather than inventing a ticker.
- Include concise rationales and operational assumptions in the response.

Slice 3 exclusions:

- No tax-aware optimization.
- No transaction-cost model.
- No fractional-share execution approval.
- No PostgreSQL persistence.
- No ChromaDB episodic memory.
- No broader finance-assistance conversation flow.
- No LLM-driven math or ticker invention for trades.

### Confirmed Slice 4 decisions

Approved for implementation: **PostgreSQL factual persistence + audit snapshots**.

Scope decision refinement:

- PostgreSQL is the durable factual source of truth for the latest accepted baseline per client.
- Analysis, generated proposal, and audit-event snapshots are also stored in PostgreSQL in this slice so the full deterministic output can be replayed before ChromaDB exists.
- Later, analysis/proposal/audit summaries can be transformed into episodic RAG memory, but ChromaDB is still excluded from Slice 4.
- Session ownership is client-scoped for now because there is no user/auth system yet.
- Use five static development clients: `client_alpha`, `client_bravo`, `client_charlie`, `client_delta`, and `client_echo`.
- Persist only after ticker resolution, validation, deterministic analysis, and proposal generation succeed.
- Persistence shape is hybrid: relational client/latest-baseline/audit rows with immutable JSONB snapshots for exact replay.
- User updates overwrite the latest accepted baseline for that client because the previous baseline is considered no longer active; audit events append every accepted replacement.
- The API response must not expose persistence metadata such as database IDs, version numbers, or persisted flags.
- If PostgreSQL persistence fails in this slice, the baseline request should fail clearly rather than silently continuing stateless.

Slice 4 exclusions:

- No ChromaDB/RAG write path yet.
- No auth/user management beyond static development clients.
- No frontend display of database persistence metadata.
- No load-existing-baseline UI yet; this slice writes the source of truth and keeps the current response contract stable.

### Updated Slice 4 architecture

```mermaid
flowchart TD
  UI[User selects static client and clicks Update] --> API[Baseline API]
  API --> Resolve[Resolve company names to tickers]
  Resolve --> Validate[Validate precise baseline]
  Validate --> Analyze[Deterministic analysis]
  Analyze --> Proposal[Deterministic proposal]
  Proposal --> Persist[PostgreSQL upsert latest client baseline]
  Persist --> Audit[Append baseline_accepted audit snapshot]
  Audit --> Response[Return same baseline response without DB metadata]
  Persist -.future.-> Episode[Future ChromaDB episodic memory]
```

### Confirmed Slice 5 decisions

Approved for implementation: **baseline-gated natural-language RAM chat only**.

Scope:

- Rebalancing chat is available only after a client has an accepted source-of-truth baseline.
- If the client has no accepted baseline, the assistant must answer that baseline details are not filled and direct the user to the source-of-truth form.
- After baseline acceptance, the user may ask natural-language rebalancing questions in chat.
- Slice 5 may apply temporary RAM-only scenario changes to target sector weights, hard constraints, liquidity bucket, defensive sectors, macro flags, and short-term-liquidity notes.
- Slice 5 must not modify holdings, shares, prices, market values, company identity, ticker identity, total portfolio value, or persisted baseline facts from chat. Those changes require **Update source of truth**.
- RAM working sessions are scoped by `client_id` because the app currently uses static clients and has no auth/user system.
- If RAM is empty, the backend should load the latest accepted PostgreSQL baseline for that `client_id`; if none exists, reject the chat request with the baseline-required message.
- Scenario changes are RAM-only in Slice 5 and are not persisted to PostgreSQL.
- The source-of-truth top panel continues to show the latest accepted baseline; chat scenario results are explicitly labeled as working-session/scenario output.
- **Remember this analysis**, summarization, ChromaDB, and episodic RAG are deferred to Slice 6.

Slice 5 exclusions:

- No ChromaDB writes or reads.
- No `Remember this analysis` button.
- No end-of-session summarization.
- No persistent scenario history.
- No LLM authority over math, holdings, valuations, or hard-rule status.

### Updated Slice 5 architecture

```mermaid
flowchart TD
  User[User selects Rebalance and sends chat] --> ChatAPI[Rebalancing chat API]
  ChatAPI --> Gate{Accepted baseline exists?}
  Gate -->|No RAM| PgLoad[Load latest baseline from PostgreSQL]
  PgLoad -->|Missing| NeedBaseline[Return: baseline details not filled]
  PgLoad -->|Found| Hydrate[Hydrate client RAM session]
  Gate -->|RAM exists| RAM[Client-scoped RAM working session]
  Hydrate --> RAM
  RAM --> Parse[Deterministic natural-language scenario parser]
  Parse --> Apply[Apply allowed temporary changes only]
  Apply --> Engine[Deterministic analysis and proposal engine]
  Engine --> Reply[Auditable chat reply + structured result]
  Reply -.not persisted.-> RAM
  Reply -.Slice 6 future.-> Episode[Remember this analysis / ChromaDB]
```

### Confirmed Slice 6 decisions

Approved for implementation: **Remember this analysis + ChromaDB episodic memory**.

Scope:

- Add local persistent ChromaDB episodic memory under `.chroma/rebalancing`.
- Add a `Remember this analysis` UI button that appears only after a rebalancing baseline exists and at least one rebalancing chat turn has occurred.
- Remembering is explicit and user-triggered; the system does not summarize and store before every response.
- Episodic records are append-only; repeated clicks create new remembered episodes.
- Chroma metadata must include `client_id` so retrieval can be scoped to the selected static client.
- `portfolio_name` is not required in episodic metadata for this slice.
- Episode content may include deterministic baseline context, scenario changes, latest analysis/proposal status, hard-rule breach summary, macro flags, and conversation context.
- The summary can use a hybrid approach: deterministic payload first, then model-generated narrative only as commentary. The model must not invent math, holdings, or rule status.
- Prior episodes are retrieved before every rebalancing chat response for the same `client_id` and used only as semantic guidance.
- Retrieved memories must be labeled as remembered guidance, not source-of-truth facts.
- Normal baseline acceptance and deterministic chat must continue if ChromaDB retrieval/write is unavailable; only the memory feature degrades.
- PostgreSQL remains the authoritative source of truth for factual baseline data.

Slice 6 exclusions:

- No global cross-client memory retrieval.
- No automatic memory replacement.
- No portfolio-name scoped retrieval yet.
- No use of episodic memory to override hard constraints, holdings, prices, market values, tickers, or deterministic math.

### Updated Slice 6 architecture

```mermaid
flowchart TD
  Chat[Rebalancing chat request] --> BaselineGate[Baseline gate]
  BaselineGate --> RAM[Client RAM working session]
  Chat --> Retrieve[Retrieve Chroma episodes scoped by client_id]
  Retrieve --> Guidance[Remembered guidance only]
  RAM --> Engine[Deterministic engine]
  Guidance --> Reply[Chat reply labels remembered context]
  Engine --> Reply
  RememberButton[User clicks Remember this analysis] --> Payload[Build deterministic episode payload]
  Payload --> Summary[Optional model narrative summary]
  Summary --> Store[Append episode to local ChromaDB]
  Store --> FutureChat[Future same-client chat retrieval]
  Pg[PostgreSQL source of truth] -.always authoritative.-> Engine
```

### Slice 7 reverted — rebalancing removed from the orchestrator

Decision (supersedes the Slice 7 decisions below): the Rebalancing Assistant is **not** called by the common assistant/orchestrator. It has many flows (baseline form, RAM working session, remember button) that do not fit the single-shot tool pattern, so it is reachable only through the dedicated **Rebalance** entrypoint and its own API (`/api/agents/rebalancing-assistant/*`).

- Removed the `run_rebalancing_assistant` tool, its input schema, and the orchestrator prompt entry.
- Removed `client_id` from `AssistantQueryRequest` and `rebalancing_response` from `AssistantQueryResponse`.
- The UI no longer sends `client_id` to the common assistant.
- Orchestrator integration may be revisited as a later slice if needed.

```mermaid
flowchart LR
  Auto[Auto chat] --> Orchestrator[Orchestrator: earnings, price, ratios, news]
  Rebalance[Rebalance entrypoint] --> RebalAPI[Rebalancing API: baseline / chat / remember]
```

### Confirmed Slice 7 decisions (superseded)

Approved for implementation: **Orchestrator integration + UI polish**.

Scope:

- Route natural-language rebalancing requests through the common assistant/orchestrator flow.
- Add a rebalancing specialist tool boundary so the orchestrator can call the existing deterministic rebalancing runtime.
- Preserve the form-first baseline gate: if a client has no accepted source-of-truth baseline, the orchestrator returns the same baseline-required message and does not invent holdings or constraints.
- Pass the selected static `client_id` from the UI to the common assistant request so rebalancing memory, PostgreSQL loading, and Chroma retrieval stay client-scoped.
- Surface orchestrated rebalancing results with the existing chat + right-hand slider pattern.
- Label orchestrated rebalancing output as deterministic working-session analysis; remembered Chroma guidance remains semantic guidance only.
- Keep all source-of-truth modifications in the RHS baseline form and **Update source of truth** flow.

Slice 7 exclusions:

- No new source-of-truth fields.
- No autonomous trade execution.
- No cross-client memory retrieval.
- No automatic promotion of chat scenarios to persisted baselines.
- No replacement of deterministic math with model-generated calculations.

### Updated Slice 7 architecture

```mermaid
flowchart TD
  User[User asks rebalancing question in Auto chat] --> UI[React sends query + selected client_id]
  UI --> AssistantAPI[Common assistant API]
  AssistantAPI --> Orchestrator[Finance assistant orchestrator]
  Orchestrator --> Tool[run_rebalancing_assistant tool]
  Tool --> Runtime[Rebalancing runtime]
  Runtime --> Gate{Accepted baseline exists?}
  Gate -->|No| NeedBaseline[Return baseline-required response]
  Gate -->|Yes| RAM[Client RAM working session]
  RAM --> Engine[Deterministic analysis/proposal]
  Engine --> Structured[Structured rebalancing chat response]
  Structured --> Slider[Existing result slider]
  Structured --> Chat[Readable chat summary]
  Pg[PostgreSQL baseline] -.authoritative.-> Runtime
  Chroma[ChromaDB episodes] -.guidance only.-> Runtime
```

### Confirmed episodic embedding decisions

Approved change to Slice 6 episodic memory: **Hugging Face embeddings**.

- Embeddings come from the hosted Hugging Face Inference API (`router.huggingface.co`, `feature-extraction` pipeline), authenticated with `HF_TOKEN`. No local `sentence-transformers`/PyTorch dependency.
- Default model: `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions), configurable via `EMBEDDING_MODEL`.
- Embeddings live behind a provider boundary in `server/app/providers/embedding/` (base + factory + `huggingface`), following the existing provider pattern.
- The placeholder token-hash embedding is removed entirely; there is no silent low-quality fallback.
- The build is not live, so existing local Chroma data is cleared rather than migrated; the collection now holds 384-dimension vectors only.
- If `HF_TOKEN` is missing or the API fails, only episodic memory degrades with a warning; baseline and deterministic chat continue.
- Tests use a test-only embedding double and never call Hugging Face.
- **Update (approved): embeddings run locally by default.** The hosted API returned 402 (no Inference Providers credits). `EMBEDDING_PROVIDER=local` (default) runs the same `all-MiniLM-L6-v2` model in-process via `fastembed` (ONNX, CPU, 384-dim, normalized), so existing Chroma vectors stay compatible. No token, cost or network call after the first model download. `EMBEDDING_PROVIDER=huggingface` keeps the hosted option, and its errors now include the response body.

```mermaid
flowchart LR
  Remember[Remember this analysis] --> Doc[Episode document]
  Chat[Rebalancing chat] --> Query[Retrieval query]
  Doc --> HF[Hugging Face embedding API<br/>all-MiniLM-L6-v2, 384d]
  Query --> HF
  HF --> Chroma[(Local ChromaDB<br/>scoped by client_id)]
  HF -. failure .-> Degrade[Memory warning only; chat continues]
```

### Updated Slice 3 architecture

```mermaid
flowchart TD
  Baseline[Accepted normalized baseline] --> Analysis[Slice 2 deltas and breaches]
  Analysis --> Targets[Target sector dollar values]
  Baseline --> Gates[Hard constraint gates]
  Targets --> Gates
  Gates -->|invalid target| Block[Blocked proposal with reasons]
  Gates -->|valid target| Sells[Sell overweight sectors]
  Sells --> Buys[Buy underweight sectors]
  Buys --> Wishlist[Wishlist tie-breaker for existing holdings only]
  Wishlist --> Shares[Whole-share estimates and residual cash]
  Shares --> Proposal[Auditable trade proposal]
  Proposal --> UI[Result slider proposal section]
```

## 22. Shared Error Response — Design Review (approved; scope narrowed to ratio_retriever + rebalancing_assistant, both done; other agents deferred)

### Problem

Every agent response model (`live_price`, `ratio_retriever`, `news_sentiment`, `earnings_call_summariser`, `orchestrator`, `rebalancing_assistant`) redeclares `request_id`, `message` and `warnings`, and builds errors its own way (`_error_response` helpers in `ratio_retriever` / `news_sentiment`, inline `status="error"` objects elsewhere, including `api/assistant.py` and `api/earnings_call_summariser.py`).

### Proposed decisions

- New pure module `utils/errors.py` (stateless shared types belong in `utils/`):
  - `ErrorInfo(code: str, message: str, retryable: bool = False)` — the single error shape.
  - `AppError(code, message, retryable=False)` — exception carrying an `ErrorInfo`.
  - `to_error_info(exc, default_code="internal_error")` — `AppError` keeps its own info; any other exception becomes `ErrorInfo(default_code, str(exc), retryable=False)`.
  - `AgentResponse(BaseModel)` — `request_id`, `message: str | None = None`, `warnings: list[str]`, `error: ErrorInfo | None = None`, plus classmethod `failed(request_id, exc, *, status="error", default_code="internal_error", **fields)`.
- Agents inherit from `AgentResponse` and keep only their own `status` literal and payload fields.
- Error branches become one line: `return XResponse.failed(request_id, exc)`. Per-agent `_error_response` helpers are deleted.
- `failed()` also sets `message = error.message` and keeps `warnings=[message]`-style behaviour where the UI reads warnings today, so the UI is unaffected.
- Subclasses that always send a message (`live_price`, `ratio_retriever`, `news_sentiment`, rebalancing baseline/chat/remember) redeclare `message: str` to keep it required. `earnings_call_summariser` and `orchestrator` already treat it as optional.
- `ProviderTraceItem` stays unchanged; `failed()` accepts `provider_trace=[...]` via `**fields` where an agent needs it.
- Frontend: `ErrorInfo` type in `web/src/api.ts` and optional `error?: ErrorInfo | null` on each response type. No UI behaviour change in this work.

### Unchanged

- `message` and `warnings` fields, each agent's own status values, `ProviderTraceItem`, HTTP status codes.

### Rollout slices (one agent per slice, tests after each)

1. `utils/errors.py` + unit tests + `ratio_retriever`.
2. `live_price`.
3. `news_sentiment`.
4. `earnings_call_summariser` (+ `api/earnings_call_summariser.py`).
5. `orchestrator` (+ `api/assistant.py`).
6. `rebalancing_assistant` (baseline, chat, remember).
7. Frontend `ErrorInfo` type and optional `error` fields.

```mermaid
flowchart LR
  Exc[Exception in agent] --> Conv[to_error_info]
  AppErr[AppError code+message] --> Conv
  Conv --> Info[ErrorInfo code, message, retryable]
  Info --> Failed[XResponse.failed request_id, exc]
  Base[AgentResponse request_id, message, warnings, error] --> X[Agent response subclasses]
  X --> Failed
  Failed --> API[FastAPI route]
  API --> Web[web ErrorInfo type, optional error field]
```

## 23. Standard Agent Response Envelope — Proposal (awaiting approval)

### Problem

Each agent has its own response class with its own status words (`accepted`, `remembered`, `needs_baseline`, `needs_clarification`, ...) and its own payload field names (`result`, `baseline`, `analysis`, `card`, ...). The UI must special-case every agent.

### Proposed envelope (one shape for every agent and endpoint)

```json
{
  "request_id": "req_ab12cd34ef56",
  "agent": "ratio_retriever",
  "status": "success | needs_input | error",
  "message": "Human-readable summary",
  "data": { "...agent-specific payload..." },
  "warnings": [],
  "error": { "code": "invalid_ticker", "message": "...", "retryable": false },
  "trace": []
}
```

- `status` is limited to three values. Agent-specific nuance moves into `error.code` (e.g. `needs_baseline` → `needs_input` + `baseline_required`; `accepted` / `remembered` → `success`).
- `data` holds the only agent-specific part, typed per agent (`AgentEnvelope[RatioData]`, `AgentEnvelope[RebalancingChatData]`).
- `error` is set only when `status != "success"`; `data` may still be present on `needs_input`.
- `trace` replaces `provider_trace` (same `ProviderTraceItem` items).
- HTTP: request validation keeps 422; every business outcome returns 200 with the envelope.

```mermaid
flowchart LR
  Agent[Agent runtime] --> Env[AgentEnvelope of T]
  Env --> Status{status}
  Status -->|success| Data[data: T]
  Status -->|needs_input / error| Err[error: ErrorInfo]
  Env --> API[FastAPI route, 200]
  API --> Web[One generic renderer for status, message, warnings, error]
  Web --> View[Per-agent view renders data only]
```

### Approved changes to section 23 (standard envelope)

- **No `trace` field.** `provider_trace` is dropped from migrated agents; observability is a separate later slice.
- Scope: `ratio_retriever` (Slice A) then `rebalancing_assistant` (Slice B). Other agents keep their current shape until migrated.
- Implemented as `AgentEnvelope[T]` in `utils/errors.py`; each agent declares only its `data` model.

## 24. Readable Schemas — Decisions (approved)

Goal: a reviewer can open one `schemas.py` and see every field without chasing nested classes.

1. Keep a class only when the JSON has a **list of objects** (one class per row type) or a genuinely reused shape.
2. **Flatten single nested objects** into the parent; mark groups with `# Section` comments instead of wrapper classes.
3. Every remaining class has a one-line docstring saying where it is used.
4. Drop fields that are always constant (e.g. ratio `period.type == "annual"`).

### Slice A — `ratio_retriever`

- `schemas.py`: 8 classes → 2: `RatioRequest`, `RatioData` (flat: identity, period, then Profitability / Valuation / Liquidity fields). `RatioResponse = AgentEnvelope[RatioData]`.
- Status mapping: `needs_clarification` → `needs_input` + `error.code = invalid_ticker`.
- Orchestrator maps a specialist `needs_input` to its own `needs_clarification`.
- UI groups ratio fields into sections with a field-name list.

```mermaid
flowchart LR
  Req[RatioRequest] --> Runtime[RatioRetrieverAgentRuntime]
  Runtime --> Provider[CompanyRatioProvider]
  Provider --> Flat[RatioData flat fields]
  Flat --> Env[AgentEnvelope of RatioData]
  Env --> UI[UI groups fields by section list]
```

### Slice B — `rebalancing_assistant` (done)

- `schemas.py`: 19 → 15 classes, grouped by banner comments (Request / Normalized baseline / Analysis / Responses); every class has a "where it is used" docstring.
- Flattened: `RebalancingHardConstraintsInput` → fields on `PortfolioBaselineRequest`; `NormalizedHardConstraints` → fields on `NormalizedPortfolioBaseline`; `RebalanceProposal` → `# Proposal` fields on `RebalancingAnalysis` (`proposal_status`, `proposal_objective`, `trade_steps`, `blocked_reasons`, `residual_cash_cents`, `proposal_assumptions`).
- Renamed rows: `PreciseHoldingInput` → `HoldingInput`, `SectorWeightInput` → `SectorTargetInput`.
- Removed: `recommendation_scope` (derivable from `proposal_status`), `memory_scope` (constant).
- Responses: `BaselineResponse = AgentEnvelope[BaselineData]`, `ChatResponse = AgentEnvelope[ChatData]`, `RememberResponse = AgentEnvelope[RememberData]`, `agent = "rebalancing_assistant"`.
- Status mapping: `accepted` / `remembered` → `success`; `needs_baseline` → `needs_input` + `baseline_required`.
- Legacy `AgentResponse` removed from `utils/errors.py`.
- Stored PostgreSQL snapshots in the old nested shape are not migrated (not live); clear `rebalancing_client_baselines` and `rebalancing_audit_events`.

```mermaid
flowchart LR
  Form[PortfolioBaselineRequest flat constraints] --> Runtime[RebalancingAssistantRuntime]
  Runtime --> Base[NormalizedPortfolioBaseline flat constraints]
  Base --> Engine[build_rebalancing_analysis]
  Engine --> Analysis[RebalancingAnalysis diagnosis + proposal fields]
  Analysis --> Env[AgentEnvelope BaselineData / ChatData]
  Env --> UI[UI reads response.data]
```

## 25. Rebalancing — Current vs Planned Investment (approved, simple version)

### Agreed decisions

- Each client has exactly two portfolio records, both persisted in PostgreSQL:
  - **Current Investment**: the single accepted baseline (`rebalancing_client_baselines`, one row per client). No version history.
  - **Planned Investment**: a single draft per client (`rebalancing_client_drafts`, one row per client), stored in the same field shape as the baseline form (`PortfolioBaselineRequest`).
- Planned Investment is empty until the user clicks **Copy from Current Investment**.
- Planned Investment actions: **Save draft**, **Discard** (deletes the draft), **Mark plan as executed** (confirmation dialog; the draft replaces Current Investment through the existing accept-baseline path, then the draft is cleared).
- Saving Current Investment (form edit or Mark as executed) **automatically clears** the Planned Investment.
- Every field is editable in Planned Investment. The chat-only vs form-only field split is removed.
- Chat and analysis always use Planned Investment. If there is no draft, chat returns `needs_input` / `draft_required` asking the user to copy from Current first.
- **Chat edits Planned Investment target sector weights** (revised; replaces the earlier read-only rule). Example: "set cash to 10% and technology to 50%". Several sectors may change in one message. (Revised again: chat may now edit holdings, shares, prices, cash amount and hard constraints too — see "Chat edits via LLM".)
- Chat edits are **validated, never auto-adjusted**. If the resulting targets do not total exactly 100%, or a sector is unknown, chat rejects with `needs_input` (`target_weights_invalid` / `unknown_sector` / `form_only_field`), explains the problem (e.g. total would be 105%, reduce other sectors by 5%), and the draft stays unchanged.
- On a valid edit, the draft is saved, re-analyzed, and the chat response returns `draft` and `applied_changes` so the Planned Investment form refreshes.
- "Remember analysis" stores the Planned Investment analysis (previously the working baseline).
- Removed: in-memory `RebalancingWorkingMemoryStore`, natural-language scenario parsing (`apply_natural_language_scenario`), and the source-of-truth mutation guard.

### Implementation notes (decided during build)

- Save draft validates with the full `PortfolioBaselineRequest` rules (partial-draft validation is deferred).
- Copy from Current converts the stored normalized baseline back to form values (cents → dollars, bps → percent); the conversion is lossless.
- Chat and remember normalize the draft through the same function as `accept_baseline` (ticker resolution + cents/bps), so analysis math is identical.
- With no RAM chat history, remember no longer requires a prior chat turn and the episode no longer includes conversation turns (linking chat history is deferred).
- `ChatData` drops `scenario_active`; it carries `draft` (updated Planned Investment, or null) and `applied_changes` (human-readable list).
- ~~Chat edit parsing is deterministic (pattern `<sector> [target|weight] to N%`).~~ Superseded by the LLM chat editor below.

### Chat edits via LLM (approved, replaces regex parsing)

- `apply_chat_edits(draft, query, model_provider)` sends the draft JSON, the query and the rules in `chat_edits.md` to the model in one structured call.
- The model returns `no_edit`, `rejected` (with a reason) or `edit` with **only the changed rows/fields**: holdings (shares, price, sector, add, remove), target sector weights (absolute %, add, remove), cash amount, and hard constraints. Saves tokens versus returning the whole draft.
- Code merges the edit into the draft and **recalculates linked values**: `market_value = shares × price` (to the cent) and `total_portfolio_value = holdings + cash`. The model never does arithmetic; a direct "set total value" request is rejected.
- The full draft is validated with `PortfolioBaselineRequest`; on failure the draft stays unchanged and chat returns `needs_input` (`edit_invalid`).
- Targets are never auto-rebalanced; if they would not total 100% the model (or validation) rejects.
- `applied_changes` is built in code by diffing old vs new draft, so the summary always matches the actual edit.
- Cost: one model call per chat message.

```mermaid
flowchart LR
  Q[Chat query] --> LLM[Model: draft + query + rules]
  D[Planned Investment draft] --> LLM
  LLM -->|changed rows only| Merge[Code merge]
  Merge --> Recalc[Recalculate market_value and total]
  Recalc --> Validate[PortfolioBaselineRequest]
  Validate -->|ok| Save[Save draft + diff summary]
  Validate -->|fail| Reject[needs_input, draft unchanged]
  Save --> Engine[build_rebalancing_analysis]
```
- Endpoints (all under `/api/agents/rebalancing-assistant`): `GET /{client_id}/draft`, `POST /{client_id}/draft/copy-from-current`, `PUT /{client_id}/draft`, `DELETE /{client_id}/draft`, `POST /{client_id}/draft/mark-executed`. All return the standard envelope; draft endpoints use `DraftData { draft: PortfolioBaselineRequest | null }`.

### Deferred to next phase

- Draft-specific validation (partial drafts, validate on Analyze / Mark as executed).
- Out-of-date plan detection (`based_on_current_version` banner).
- Current Investment version history.
- Linking chat history to a draft or to the main baseline.
- Chat editing non-target fields (holdings, prices, constraints) and relative edits ("increase by 5%").
- Multiple plans per portfolio.

```mermaid
stateDiagram-v2
    [*] --> NoDraft
    NoDraft --> Draft: Copy from Current
    Draft --> Draft: Edit + Save draft / Chat edits targets (validated)
    Draft --> NoDraft: Discard
    Draft --> NoDraft: Mark plan as executed (draft becomes Current)
    Draft --> NoDraft: Current edited via form (auto-clear)
```

### Slices

1. **database/**: `rebalancing_client_drafts` (`client_id` PK → clients, `draft_snapshot JSONB`, `updated_at`) and store methods `load_draft`, `save_draft`, `delete_draft`.
2. **server/**: reusable normalization; draft endpoints; `accept_baseline` clears the draft; chat and remember read the draft; in-memory store and scenario parsing removed; tests updated.
3. **web/**: Current Investment and Planned Investment sections, empty-draft Copy button, Save / Discard / Mark-as-executed controls, chat wired to the draft.

## 26. Rebalancing Assistant — Agent with Tools, Chat History, Remember, Clear Memory (approved; slices 1–3 implemented)

Implementation notes: the assistant lives in `assistant.py` / `assistant.md`; `update_draft` runs at most once per message; drafts saved before analysis caching are analyzed once on first use. Remember builds the exchange, draft changes and analysis summary in code, then makes one optional LLM call to add a short "Decision summary" line; if that call fails, the episode is still stored without it and a warning is returned. Chat replies are kept client-side; refreshing the page clears the transcript.

### Agreed decisions

- **Investment form** = Current Investment (entered and saved). **Draft form** = Planned Investment (working copy that chat edits). Analysis always runs on the draft.
- **Apply draft to investment** = the existing **Mark plan as executed** action (draft replaces Current, draft cleared). No new endpoint; the UI label may be renamed.
- **Rebalancing Assistant agent** (LLM) answers chat and has two tools:
  - `update_draft`: the existing `apply_chat_edits` flow (changed rows only, code recalculates, schema validates, saves).
  - `run_analysis`: the deterministic `build_rebalancing_analysis` engine. It is an "agent as tool" in structure but does **no LLM math**; the assistant LLM only explains its exact figures.
- **Analysis runs only when the draft changes** (chat edit, Save draft, Copy from Current). The latest analysis is stored with the draft; plain questions reuse it, so no engine run and no extra cost.
- **Chat history is sent by the client** on every request, capped at the **last 10 turns** to bound cost and context. Draft and analysis always come from the server, never from the client.
- **Remember my decision** stores only the **last exchange and its related content**: last user message, assistant reply, draft changes from that turn (`applied_changes`), and a short analysis summary. Not the full draft.
- **Clear episodic memory** deletes **all** remembered decisions for the `client_id` (ChromaDB entries + Postgres episode rows). Drafts, baseline and audit records are untouched.
- When chat changes a value, the **Draft form updates immediately and highlights the changed fields**.
- Both agents (assistant + analysis tool) may live in the same module.

```mermaid
flowchart LR
  UI[Chat: query + last 10 turns] --> A[Rebalancing Assistant LLM]
  A -->|tool| U[update_draft: apply_chat_edits]
  U -->|draft changed| R[run_analysis: deterministic engine]
  R --> S[(Draft + latest analysis in Postgres)]
  A -->|question only| S
  S --> A
  A --> Reply[Reply + draft + applied_changes + changed fields]
  Reply --> Rem[Remember my decision: last turn + changes + analysis summary]
  Rem --> M[(Episodic memory: Chroma + Postgres)]
  Clear[Clear memory] -->|delete all for client| M
```

### Proposed slices

1. **database/**: add `latest_analysis JSONB` to `rebalancing_client_drafts`; store method to delete all episodes for a client (Postgres + Chroma).
2. **server/**: assistant LLM with `update_draft` / `run_analysis` tools; analysis cached on draft change; `RebalancingChatRequest.history` (max 10 turns); Remember stores last turn + changes + analysis summary; `DELETE /{client_id}/memory`; tests with fake model.
3. **web/**: Investment and Draft forms side by side, chat panel with history, "Remember my decision" button, "Clear memory" action, changed-field highlighting, "Apply draft to investment" label.

## 27. Architecture Refinements — Wrapper Removal & Standardization (approved)

### Wrapper Removal (Slice: tools cleanup)

**Problem:** Wrapper classes like `TickerResolverTool` and `EarningsCallPeriodResolverTool` added unnecessary indirection. Caching logic was incorrectly placed in wrappers instead of base providers.

**Decisions:**
- **`TickerResolverTool` removed** — Caching logic moved to `TickerResolver` base class (`server/app/providers/ticker/base.py`). Base class now has `get()` method that handles cache lookup → resolution → cache storage. Child classes only implement `resolve()` (abstract, no caching).
- **`EarningsCallPeriodResolverTool` removed** — Orchestrator calls `period_resolver.resolve_targets()` directly.
- **All agents call providers directly** — No wrapper layer needed.
- **`server/app/tools/finance.py`** — Now only contains `OrchestratorToolError` (can be deleted if unused).
- **`server/app/agents/orchestrator/tools.py`** — Deleted (compatibility shim, never used).

**Caching pattern in `TickerResolver.get()`:**
```python
async def get(self, company_name: str) -> TickerResolution:
    # 1. Try cache lookup
    # 2. If cache hit: return with cache_status="hit"
    # 3. If cache miss/unavailable: call resolve() (abstract, implemented by child)
    # 4. Store in cache (if available)
    # 5. Return with cache_status="stored" / "unavailable"
```

**Status:** Implemented. Tests passing.

### Agent Standardization (Slice: error handling consistency)

**Problem:** Each specialist agent had different error handling patterns, response shapes, and status codes. UI had to special-case every agent.

**Decisions:**
- **All agents use `AppError` from `utils.errors`** — Consistent error codes (`invalid_ticker`, `provider_error`, `not_found`) and `retryable` flag.
- **All agents use `AgentEnvelope[T]`** — Standard response shape with `request_id`, `agent`, `status` (success/needs_input/error), `message`, `data`, `warnings`, `error`.
- **Consistent error handling pattern:**
  ```python
  try:
      result = await provider.method()
  except ProviderNotFoundError:
      return Response.failed(request_id, AGENT, AppError("invalid_ticker", MESSAGE), status="needs_input")
  except ProviderError as exc:
      error = AppError("provider_error", str(exc), retryable=True)
      return Response.failed(request_id, AGENT, error)
  return Response.ok(request_id, AGENT, message, data)
  ```
- **`AGENT` constant** — Module-level constant in each agent (`AGENT = "live_price"`, `AGENT = "news_sentiment"`, etc.).
- **`Response.ok()` / `Response.failed()`** — Helper methods on `AgentEnvelope`.

**Agents standardized:**
- ✅ `ratio_retriever` (reference pattern)
- ✅ `live_price`
- ✅ `news_sentiment`
- ✅ `earnings_call_summariser`
- ✅ `rebalancing_assistant` (already used pattern)

**Agent wrappers exposed as tools:**
- Pattern: `server/app/agents/<agent_name>/agent_as_tool.py`
- Contains tool wrapper for orchestrator to call (e.g., `LivePriceTool`, `NewsSentimentTool`)
- Keeps agent-specific tool logic with the agent, not in centralized `tools/` directory

**Status:** Implemented. 77 tests passing.

### File Structure Changes

**Deleted:**
- `server/app/agents/orchestrator/tools.py` — Compatibility shim, never imported
- `server/app/tools/finance.py` — Wrapper classes removed (only `OrchestratorToolError` remains)

**Added:**
- `server/app/agents/earnings_call_summariser/agent_as_tool.py`
- `server/app/agents/live_price/agent_as_tool.py`
- `server/app/agents/ratio_retriever/agent_as_tool.py`
- `server/app/agents/news_sentiment/agent_as_tool.py`

**Modified:**
- `server/app/providers/ticker/base.py` — Added caching to `get()` method
- `server/app/agents/orchestrator/runtime.py` — Direct provider calls, removed wrapper imports
- All agent `runtime.py` files — Standardized error handling with `AppError`
- All agent `schemas.py` files — `Response = AgentEnvelope[Data]` type aliases

**Status:** Complete. All imports updated, tests passing.
