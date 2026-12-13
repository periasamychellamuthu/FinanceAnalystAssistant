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

## 8. Top-level Orchestrator Agent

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

## 9. Long Transcript Strategy

The desired behavior is:

1. If transcript is small enough, summarize directly into the final JSON card.
2. If transcript is large, split into meaningful chunks.
3. Summarize each chunk into shorter structured partial summaries.
4. Merge partial summaries.
5. Pass the merged summary/context to the final model call.
6. Validate the final result against the JSON schema.

Decision: proceed with **Option C — map-reduce with evaluator gate** as the target long-transcript architecture. The pipeline is: chunk transcript → summarize chunks into structured partial summaries → merge partial summaries → run final JSON-card generation → validate schema → run evaluator checks for unsupported claims, missing major themes, malformed evidence, and confidence issues. The first implementation may keep evaluator checks simple, but the contract should leave room for stricter gates.

## 10. Persistence Decision

Current preference: **do not store anything for this first agent slice**.

The initial agent may be stateless:

- Request in.
- Resolve targets.
- Fetch transcript(s).
- Run summarization.
- Return JSON list.

Persistence, audit logs, saved reports, transcript retention, and draft/final review workflows may be added later when required.

Important future note: if transcripts or intermediate summaries are stored later, retention/redaction controls must be designed because transcripts may be licensed or sensitive.

## 11. Review State Decision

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

## 12. Architecture Diagram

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
  SizeCheck -->|No| FinalLLM[Final structured summarisation]
  SizeCheck -->|Yes| Chunk[Chunk transcript]
  Chunk --> PartialLLM[Chunk-level partial summaries]
  PartialLLM --> Merge[Merge partial summaries]
  Merge --> FinalLLM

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

- Add simple transcript chunking inside the earnings-call summariser specialist.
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

Latest UI decision: the right-hand result area should behave like a collapsible slider/drawer. It stays hidden when there is no result, opens for successful responses, and also opens for error responses. Details should be shown in one continuous view, not tabs. Error details should also render inside the slider. The visual aesthetic should match the Trading Desk Dark reference, but sizing should stay compact like the earlier usable version: smaller sidebar, smaller text, smaller chat spacing, no oversized 100% zoom layout, and no horizontal overflow.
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
