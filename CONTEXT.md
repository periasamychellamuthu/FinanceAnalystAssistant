# Context Glossary

This glossary defines product/domain language only. It intentionally avoids implementation details.

## Agent

A specialized capability that accepts a task, may use tools, and returns a structured result. Agents may be called directly by a user-facing orchestrator or by another agent.

## Orchestrator Agent

The coordinating agent behind the common assistant/chat entrypoint. It receives a plain user query, uses the configured model to choose the target agent and extract required details, asks a follow-up question when details are missing, and calls tools such as ticker resolution or specialist agents. Currently it routes to the Earnings-call Summariser Agent.

## Earnings-call Summariser Agent

A specialized agent that receives resolved transcript targets, obtains one or more earnings-call transcripts, and returns structured fund-manager JSON cards.

## Fund-manager JSON Card

A compact structured summary of an earnings call intended for fund-manager review. It includes decision-useful sections such as executive summary, business performance, financial highlights, guidance, risks, opportunities, management tone, takeaways, red flags, confidence, and evidence.

## Transcript Target

One concrete transcript lookup created from the resolved ticker and period. It is a list because one user request can ask for multiple calls, such as all quarters in a fiscal year.

## Transcript Provider

A source that can return earnings-call transcripts or transcript metadata for a resolved transcript target.

## Model Provider

A model access boundary representing the provider used for language-model inference. It may represent Gemini, OpenAI, Anthropic, a local model, or a user-provided endpoint.

## Evidence

A structured reference supporting a generated claim, usually including the claim, transcript quote, speaker when known, and approximate location in the transcript.

## Evidence Reference

A local identifier, such as `ev_001`, used inside one JSON card to link a bullet or takeaway back to an Evidence item in that same response. It is not assumed to be a database identifier unless persistence is introduced later.

## Natural-language Request

A user-authored free-text instruction that expresses the desired earnings-call task, company, and period in ordinary language.

## Structured Request

A machine-readable request that supplies explicit fields such as company name, ticker, fiscal year, and fiscal quarter. It may come from a UI form, automated test, orchestrator, or another agent.

## Canonical Earnings-call Request

The single clean internal request shape used by the Earnings-call Summariser Agent after input has been resolved. In simple words, canonical means “one standard format,” so the runtime does not need to care whether the original input came from chat, a form, or another agent.

## Draft

A generated report/card state indicating the result is not yet marked as final by an analyst.

## Final

A report/card state indicating an analyst has accepted it as the final version for use.

## Live Price Agent

A specialized agent that receives an already-known ticker and returns the latest available stock price as a structured result and short user-facing message. It does not resolve company names itself.

## Latest Stock Price

The most recent price returned by a market data provider for a ticker, including price value, currency, timestamp, market/exchange context when available, and source.

## Ratio Retriever Agent

A specialized agent that receives an already-known ticker and returns the latest available annual profitability, valuation, and liquidity ratios as a structured result and short user-facing message. It does not resolve company names itself.

## Ratio Tool

A reusable tool that calls the Ratio Retriever Agent for a known ticker. The Orchestrator Agent may use it after resolving a company name to a ticker.

## Financial Ratio

A calculated company metric used to evaluate profitability, valuation, or liquidity. In this product, ratio results are grouped into profitability, valuation, and liquidity sections.

## News Sentiment Agent

A specialized agent that finds recent news for a requested company, evaluates whether each article qualifies, and describes potential market impact for the company's stock.

## News Quality Score

A score from 0 to 1 for an article's relevance, credibility, and recency. It determines whether a qualifying article can be accepted; it does not indicate whether the news is positive or negative.

## Market Impact

The qualitative direction of the potential effect of a news article or set of accepted articles on the requested company's stock: Positive, Negative, or Neutral. It describes what the news may imply, not a price forecast or an observed price change.

## Rebalancing Assistant Agent

A specialized agent that evaluates a portfolio against user-provided rules, diagnoses allocation or policy breaches, and proposes auditable trade steps to move the portfolio toward the desired constraints.

## Portfolio Baseline

The currently accepted portfolio state for a rebalancing session, including valuation, holdings, weights, and rules. When the user explicitly updates the baseline, the latest accepted baseline replaces the prior active baseline.

## Source of Truth

The authoritative portfolio facts and hard rules used for deterministic analysis. For the rebalancing workflow, these are the latest accepted user inputs shown in the top source-of-truth section and persisted as factual records.

## Static Client

A temporary selectable client identity used before a full user/account system exists. It scopes the active rebalancing source of truth to a client.

## Hard Constraint

A non-negotiable portfolio rule that recommendations must satisfy or explicitly report as impossible to satisfy. Examples include maximum sector exposure or minimum defensive-sector allocation.

## Episodic Memory

A semantic memory of prior conversation logic, outcomes, market regime context, and lessons learned. It may guide future analysis but does not override source-of-truth portfolio facts or hard constraints.

## Remembered Analysis

A user-approved rebalancing conversation summary saved as episodic memory. It can provide future guidance for the same client, but it is not a portfolio fact and cannot override the source of truth.
