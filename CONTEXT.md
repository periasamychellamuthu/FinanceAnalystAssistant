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
