"""Runtime boundary for the news sentiment specialist agent.

The runtime resolves a company name to a ticker, fetches live hybrid news,
and uses one Gemini judge call per candidate to evaluate both article quality
and per-article potential market impact.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace
from datetime import datetime, timezone

from utils.errors import AppError
from utils.ids import new_request_id
from app.agents.earnings_call_summariser.schemas import ProviderTraceItem
from app.providers.model.base import ModelProvider, ModelProviderError
from app.providers.model.factory import get_model_provider
from app.providers.news.base import CompanyNewsArticle, CompanyNewsProvider, CompanyNewsProviderError
from app.providers.news.factory import get_company_news_provider, get_web_search_news_provider
from app.providers.ticker.factory import get_ticker_resolver
from app.tools.finance import OrchestratorToolError

from .schemas import (
    MarketImpactAssessment,
    NewsArticle,
    NewsQualityAssessment,
    NewsQualityJudgeOutput,
    NewsSentimentRequest,
    NewsSentimentResult,
    NewsSentimentResponse,
)

AGENT = "news_sentiment"
MAX_ROUNDS = 2
QUALITY_THRESHOLD = 0.7
FRESHNESS_WINDOW_SECONDS = 48 * 60 * 60


class NewsSentimentRuntime(ABC):
    """Runtime contract callable directly now and by the orchestrator later."""

    @abstractmethod
    async def invoke(self, request: NewsSentimentRequest) -> NewsSentimentResponse:
        raise NotImplementedError


class NewsSentimentAgentRuntime(NewsSentimentRuntime):
    """Fetch and quality-gate recent company news."""

    def __init__(
        self,
        news_provider: CompanyNewsProvider | None = None,
        model_provider: ModelProvider | None = None,
        web_search_news_provider: CompanyNewsProvider | None = None,
    ) -> None:
        self.news_provider = news_provider
        self.model_provider = model_provider
        self.web_search_news_provider = web_search_news_provider

    async def invoke(self, request: NewsSentimentRequest) -> NewsSentimentResponse:
        request_id = new_request_id()
        provider_trace: list[ProviderTraceItem] = []

        try:
            ticker_resolution = await get_ticker_resolver().get(request.company_name)
        except Exception as exc:
            message = str(exc) or "Could not resolve a reliable ticker for that company."
            error = AppError("ticker_resolution_error", message)
            return NewsSentimentResponse.failed(
                request_id, AGENT, error, status="needs_input",
                data=NewsSentimentResult(
                    company_name=request.company_name,
                    ticker="",
                    requested_news_count=request.news_count,
                    ticker_source="error",
                    articles=[],
                    provider_trace=[
                        ProviderTraceItem(
                            provider="ticker_resolver",
                            action="resolve_ticker",
                            status="error",
                            detail=message,
                        )
                    ],
                )
            )

        company = ticker_resolution.company_name or request.company_name
        cache_detail = _cache_detail(ticker_resolution.cache_status, ticker_resolution.cache_expires_at)
        provider_trace.append(
            ProviderTraceItem(
                provider=ticker_resolution.source,
                action="resolve_ticker",
                status="success",
                detail=f"Resolved ticker via ticker-fetching tool{cache_detail}.",
            )
        )

        yfinance_provider = self.news_provider or get_company_news_provider()
        web_search_provider = self.web_search_news_provider or get_web_search_news_provider()
        model_provider = self.model_provider or get_model_provider()
        accepted: list[NewsArticle] = []
        rejected_count = 0
        seen_keys: set[str] = set()
        rounds_completed = 0

        for round_number, news_provider in (
            (1, yfinance_provider),
            (2, web_search_provider),
        ):
            if len(accepted) >= request.news_count:
                break

            limit = request.news_count if round_number == 1 else min(20, max(request.news_count * 4, request.news_count + 5))
            try:
                candidates = await news_provider.get_company_news(
                    ticker_resolution.ticker,
                    company,
                    limit=limit,
                )
            except CompanyNewsProviderError as exc:
                message = str(exc) or "Company news retrieval failed."
                error = AppError("provider_error", message, retryable=True)
                return NewsSentimentResponse.failed(
                    request_id, AGENT, error,
                    data=NewsSentimentResult(
                        company_name=company,
                        ticker=ticker_resolution.ticker,
                        requested_news_count=request.news_count,
                        ticker_source=ticker_resolution.source,
                        articles=[],
                        provider_trace=provider_trace + [
                            ProviderTraceItem(
                                provider=news_provider.name,
                                action=f"fetch_news_round_{round_number}",
                                status="error",
                                detail=message,
                            )
                        ],
                    )
                )

            rounds_completed = round_number
            provider_trace.append(
                ProviderTraceItem(
                    provider=news_provider.name,
                    action=f"fetch_news_round_{round_number}",
                    status="success",
                    detail=f"Fetched {len(candidates)} candidate articles with limit {limit}.",
                )
            )

            traced_candidates = [_with_provider_trace(candidate, news_provider.name) for candidate in candidates]
            unseen = _deduplicate_candidates(traced_candidates, seen_keys)
            to_evaluate = unseen[: request.news_count]
            provider_trace.append(
                ProviderTraceItem(
                    provider=news_provider.name,
                    action=f"deduplicate_news_round_{round_number}",
                    status="success",
                    detail=f"Evaluating {len(to_evaluate)} unseen candidates; {len(seen_keys)} total seen.",
                )
            )

            for candidate in to_evaluate:
                try:
                    judged, impact = await _judge_article_quality(model_provider, candidate, company, ticker_resolution.ticker)
                except ModelProviderError as exc:
                    message = str(exc) or "Gemini article quality and impact evaluation failed."
                    error = AppError("provider_error", message, retryable=True)
                    return NewsSentimentResponse.failed(
                        request_id, AGENT, error,
                        data=NewsSentimentResult(
                            company_name=company,
                            ticker=ticker_resolution.ticker,
                            requested_news_count=request.news_count,
                            ticker_source=ticker_resolution.source,
                            articles=[],
                            provider_trace=provider_trace + [
                                ProviderTraceItem(
                                    provider=model_provider.name,
                                    action=f"judge_news_quality_round_{round_number}",
                                    status="error",
                                    detail=message,
                                )
                            ],
                        )
                    )

                if _is_accepted(judged):
                    accepted.append(_to_response_article(candidate, judged, impact))
                    if len(accepted) >= request.news_count:
                        break
                else:
                    rejected_count += 1

            provider_trace.append(
                ProviderTraceItem(
                    provider=model_provider.name,
                    action=f"judge_news_quality_round_{round_number}",
                    status="success",
                    detail=f"Accepted {len(accepted)} of requested {request.news_count} after round {round_number}.",
                )
            )

        accepted = accepted[: request.news_count]
        overall_impact = _aggregate_overall_impact(accepted, company, ticker_resolution.ticker) if accepted else None

        result = NewsSentimentResult(
            company_name=company,
            ticker=ticker_resolution.ticker,
            requested_news_count=request.news_count,
            accepted_count=len(accepted),
            rejected_count=rejected_count,
            rounds_completed=rounds_completed,
            max_rounds=MAX_ROUNDS,
            ticker_source=ticker_resolution.source,
            ticker_cache_status=ticker_resolution.cache_status,
            ticker_cache_expires_at=ticker_resolution.cache_expires_at,
            articles=accepted,
            impact_unavailable=not accepted,
            overall_impact=overall_impact,
            provider_trace=provider_trace,
        )
        status = "success" if len(accepted) >= request.news_count else "partial_success"
        message = _format_message(result)
        warnings = [] if accepted else ["No qualifying news passed the quality gate; market impact is unavailable."]
        if 0 < len(accepted) < request.news_count:
            warnings.append(
                f"Partial result: {len(accepted)} of {request.news_count} requested articles qualified after {rounds_completed} round(s)."
            )

        return NewsSentimentResponse.ok(request_id, AGENT, message, result, warnings=warnings if warnings else None)


def _cache_detail(cache_status: str | None, expires_at: str | None) -> str:
    if not cache_status:
        return ""
    detail = f" with cache status `{cache_status}`"
    if expires_at:
        detail += f" until {expires_at}"
    return detail


def _with_provider_trace(article: CompanyNewsArticle, provider_name: str) -> CompanyNewsArticle:
    if article.found_via:
        return article
    return replace(article, found_via=provider_name)


def _deduplicate_candidates(candidates: list[CompanyNewsArticle], seen_keys: set[str]) -> list[CompanyNewsArticle]:
    unseen: list[CompanyNewsArticle] = []
    for candidate in candidates:
        keys = _article_keys(candidate)
        if any(key in seen_keys for key in keys):
            continue
        seen_keys.update(keys)
        unseen.append(candidate)
    return unseen


def _article_keys(article: CompanyNewsArticle) -> set[str]:
    keys: set[str] = set()
    url = article.url.strip().lower()
    title = article.title.strip().lower()
    if url:
        keys.add(url)
    if title:
        keys.add(title)
    return keys


async def _judge_article_quality(
    model_provider: ModelProvider,
    article: CompanyNewsArticle,
    company_name: str,
    ticker: str,
) -> tuple[NewsQualityAssessment, MarketImpactAssessment]:
    prompt = _quality_prompt(article, company_name, ticker)
    judged = await model_provider.invoke_structured(prompt, NewsQualityJudgeOutput)
    within_48_hours = _is_recent(article.published_at) and judged.within_48_hours
    company_match = judged.company_match
    score = judged.score if company_match and within_48_hours else min(judged.score, QUALITY_THRESHOLD - 0.01)
    rationale = judged.rationale
    if article.published_at is None:
        rationale = f"Known publication time is required. {rationale}"
    elif not _is_recent(article.published_at):
        rationale = f"Article is older than the 48-hour freshness window. {rationale}"

    quality = NewsQualityAssessment(
        relevance=judged.relevance,
        credibility=judged.credibility,
        recency=judged.recency,
        score=max(0, min(score, 1)),
        company_match=company_match,
        within_48_hours=within_48_hours,
        rationale=rationale,
    )
    impact = MarketImpactAssessment(
        label=judged.impact_label,
        rationale=judged.impact_rationale,
        confidence=judged.impact_confidence,
        evidence_urls=[article.url] if article.url else [],
    )
    return quality, impact


def _quality_prompt(article: CompanyNewsArticle, company_name: str, ticker: str) -> str:
    published_at = article.published_at.isoformat() if article.published_at else "unknown"
    return f"""
You are judging whether one news article should be accepted for a stock-news sentiment workflow.
Return only the requested structured fields.

Company: {company_name}
Ticker: {ticker}
Current UTC time: {datetime.now(timezone.utc).isoformat()}

Acceptance policy:
- company_match must be true only when the article clearly concerns the company, the ticker, or an obvious verified alias.
- within_48_hours must be true only when the publication time is known and within the last 48 hours.
- Score is 0 to 1 and should combine relevance, source credibility, and recency.
- Credible sources include major financial/news publishers, established business press, exchange filings, and reputable wire services.
- Do not treat positive or negative sentiment as quality. Quality still only decides whether the article is accepted.
- Also assign potential market impact in this same response using impact_label, impact_rationale, and impact_confidence.
- impact_label must be exactly one of: positive, negative, neutral.
- Positive means the news is likely directionally supportive for investor perception of this company's stock.
- Negative means the news is likely directionally harmful for investor perception of this company's stock.
- Neutral means the article may qualify as company news but has no clear directional market impact.
- This is a qualitative assessment only, not a price forecast and not a claim about observed price movement.
- Base impact only on the article title, source, publication time, summary, URL, and requested company/ticker.

Article:
Title: {article.title}
Source: {article.source}
Source domain: {article.source_domain or "unknown"}
Published at UTC: {published_at}
Summary: {article.summary or "No summary provided."}
URL: {article.url}
""".strip()


def _is_recent(published_at: datetime | None) -> bool:
    if published_at is None:
        return False
    normalized = published_at.astimezone(timezone.utc) if published_at.tzinfo else published_at.replace(tzinfo=timezone.utc)
    age_seconds = (datetime.now(timezone.utc) - normalized).total_seconds()
    return 0 <= age_seconds <= FRESHNESS_WINDOW_SECONDS


def _is_accepted(quality: NewsQualityAssessment) -> bool:
    return quality.company_match and quality.within_48_hours and quality.score >= QUALITY_THRESHOLD


def _to_response_article(
    article: CompanyNewsArticle,
    quality: NewsQualityAssessment,
    impact: MarketImpactAssessment,
) -> NewsArticle:
    published_at = None
    if article.published_at:
        published_at = article.published_at.astimezone(timezone.utc).isoformat()
    return NewsArticle(
        title=article.title,
        source=article.source,
        url=article.url,
        published_at=published_at,
        summary=article.summary,
        found_via=article.found_via,
        quality=quality,
        impact=impact,
        source_sentiment_label=article.source_sentiment_label,
        source_sentiment_score=article.source_sentiment_score,
    )


def _aggregate_overall_impact(
    articles: list[NewsArticle],
    company_name: str,
    ticker: str,
) -> MarketImpactAssessment:
    positive_count = sum(1 for article in articles if article.impact and article.impact.label == "positive")
    negative_count = sum(1 for article in articles if article.impact and article.impact.label == "negative")
    neutral_count = sum(1 for article in articles if article.impact and article.impact.label == "neutral")

    if positive_count > negative_count:
        label = "positive"
    elif negative_count > positive_count:
        label = "negative"
    else:
        label = "neutral"

    confidence_values = [article.impact.confidence for article in articles if article.impact]
    average_confidence = sum(confidence_values) / len(confidence_values) if confidence_values else 0
    if positive_count and negative_count and positive_count == negative_count:
        average_confidence = min(average_confidence, 0.55)

    evidence_urls = [article.url for article in articles if article.url]
    rationale = _overall_impact_rationale(
        label=label,
        positive_count=positive_count,
        negative_count=negative_count,
        neutral_count=neutral_count,
        company_name=company_name,
        ticker=ticker,
    )
    return MarketImpactAssessment(
        label=label,
        rationale=rationale,
        confidence=round(max(0, min(average_confidence, 1)), 2),
        evidence_urls=evidence_urls,
    )


def _overall_impact_rationale(
    *,
    label: str,
    positive_count: int,
    negative_count: int,
    neutral_count: int,
    company_name: str,
    ticker: str,
) -> str:
    counts = (
        f"{positive_count} positive, {negative_count} negative, "
        f"and {neutral_count} neutral accepted article(s)"
    )
    if label == "positive":
        return (
            f"Overall potential impact for {company_name} (`{ticker}`) is positive because accepted article impacts lean positive: {counts}."
        )
    if label == "negative":
        return (
            f"Overall potential impact for {company_name} (`{ticker}`) is negative because accepted article impacts lean negative: {counts}."
        )
    return (
        f"Overall potential impact for {company_name} (`{ticker}`) is neutral because accepted article impacts are balanced or directionally weak: {counts}."
    )


def _format_message(result: NewsSentimentResult) -> str:
    impact_suffix = f" Overall potential impact: {result.overall_impact.label}." if result.overall_impact else ""
    if result.accepted_count >= result.requested_news_count:
        return (
            f"Found {result.accepted_count} qualifying recent news item"
            f"{'s' if result.accepted_count != 1 else ''} for {result.company_name} (`{result.ticker}`) "
            f"after {result.rounds_completed} round(s).{impact_suffix}"
        )
    if result.accepted_count > 0:
        return (
            f"Found {result.accepted_count} of {result.requested_news_count} requested qualifying news items "
            f"for {result.company_name} (`{result.ticker}`) after {result.rounds_completed} round(s).{impact_suffix}"
        )
    return (
        f"No qualifying recent news passed the quality gate for {result.company_name} (`{result.ticker}`) "
        f"after {result.rounds_completed} round(s); market impact is unavailable."
    )
