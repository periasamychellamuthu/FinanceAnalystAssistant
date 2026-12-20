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
