import { FormEvent, useEffect, useMemo, useState } from 'react';
import {
  fetchHealth,
  fetchLivePrice,
  fetchNewsSentiment,
  fetchRatios,
  FiscalQuarter,
  PeriodType,
  queryAssistant,
  summariseEarningsCall,
} from './api';

const periodTypes: PeriodType[] = [
  'latest',
  'latest_in_fiscal_year',
  'all_in_fiscal_year',
  'specific_year',
  'specific_quarter',
];

const fiscalQuarters: FiscalQuarter[] = ['Q1', 'Q2', 'Q3', 'Q4'];
type Entrypoint = 'assistant' | 'earnings' | 'live_price' | 'ratio_retriever' | 'news_sentiment';
type AnyRecord = Record<string, unknown>;

interface StructuredBullet {
  title?: string;
  detail?: string;
  evidence_refs?: string[];
}

interface ProviderTraceItem {
  provider?: string;
  action?: string;
  status?: string;
  detail?: string;
}

interface EvidenceItem {
  id?: string;
  claim?: string;
  evidence_quote?: string;
  speaker?: string;
  approx_location?: string;
}

interface FundManagerCard {
  company?: string;
  ticker?: string;
  period?: { fiscal_year?: number; fiscal_quarter?: string };
  headline?: string;
  executive_summary?: string;
  business_performance?: StructuredBullet[];
  financial_highlights?: StructuredBullet[];
  guidance?: StructuredBullet[];
  risks_and_headwinds?: StructuredBullet[];
  opportunities?: StructuredBullet[];
  management_tone?: { label?: string; rationale?: string };
  analyst_questions?: StructuredBullet[];
  fund_manager_takeaways?: StructuredBullet[];
  red_flags?: StructuredBullet[];
  confidence?: { label?: string; rationale?: string };
  evidence?: EvidenceItem[];
}

interface EarningsResponse {
  request_id?: string;
  status?: string;
  cards?: FundManagerCard[];
  warnings?: string[];
  missing_transcripts?: unknown[];
  provider_trace?: ProviderTraceItem[];
}

interface LivePriceResponse {
  request_id?: string;
  status?: string;
  message?: string;
  result?: {
    company?: string;
    ticker?: string;
    price?: { value?: number; currency?: string; as_of?: string };
    market?: { exchange?: string; market_state?: string };
    source?: string;
  };
  warnings?: string[];
  provider_trace?: ProviderTraceItem[];
}

interface RatioRetrieverResponse {
  request_id?: string;
  status?: string;
  message?: string;
  result?: {
    company?: string;
    ticker?: string;
    period?: { type?: string; fiscal_year?: number; date?: string };
    ratios?: {
      profitability?: Record<string, number | null | undefined>;
      valuation?: Record<string, number | null | undefined>;
      liquidity?: Record<string, number | null | undefined>;
    };
    source?: string;
  };
  warnings?: string[];
  provider_trace?: ProviderTraceItem[];
}

interface NewsQualityAssessment {
  relevance?: number;
  credibility?: number;
  recency?: number;
  score?: number;
  company_match?: boolean;
  within_48_hours?: boolean;
  rationale?: string;
}

interface MarketImpactAssessment {
  label?: 'positive' | 'negative' | 'neutral';
  rationale?: string;
  confidence?: number;
  evidence_urls?: string[];
}

interface NewsArticle {
  title?: string;
  source?: string;
  url?: string;
  published_at?: string;
  summary?: string;
  sample?: boolean;
  quality?: NewsQualityAssessment;
  impact?: MarketImpactAssessment;
  source_sentiment_label?: string;
  source_sentiment_score?: number;
  found_via?: string;
}

interface NewsSentimentResponse {
  request_id?: string;
  status?: string;
  message?: string;
  result?: {
    company_name?: string;
    ticker?: string;
    requested_news_count?: number;
    max_news_count?: number;
    accepted_count?: number;
    rejected_count?: number;
    rounds_completed?: number;
    max_rounds?: number;
    run_mode?: string;
    ticker_source?: string;
    ticker_cache_status?: string;
    ticker_cache_expires_at?: string;
    articles?: NewsArticle[];
    impact_unavailable?: boolean;
    overall_impact?: MarketImpactAssessment;
  };
  warnings?: string[];
  provider_trace?: ProviderTraceItem[];
}

interface AssistantResponse {
  status?: string;
  message?: string;
  follow_up_question?: string;
  earnings_call_response?: EarningsResponse;
  live_price_response?: LivePriceResponse;
  ratio_retriever_response?: RatioRetrieverResponse;
  news_sentiment_response?: NewsSentimentResponse;
}

function isRecord(value: unknown): value is AnyRecord {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function asAssistantResponse(value: unknown): AssistantResponse | null {
  return isRecord(value) ? (value as AssistantResponse) : null;
}

function asEarningsResponse(value: unknown): EarningsResponse | null {
  if (!isRecord(value)) return null;
  const response = value as AssistantResponse;
  if (response.earnings_call_response) return response.earnings_call_response;
  return Array.isArray((value as EarningsResponse).cards) ? (value as EarningsResponse) : null;
}

function asLivePriceResponse(value: unknown): LivePriceResponse | null {
  if (!isRecord(value)) return null;
  const response = value as AssistantResponse;
  if (response.live_price_response) return response.live_price_response;
  return isRecord((value as LivePriceResponse).result) && isRecord((value as LivePriceResponse).result?.price) ? (value as LivePriceResponse) : null;
}

function asRatioRetrieverResponse(value: unknown): RatioRetrieverResponse | null {
  if (!isRecord(value)) return null;
  const response = value as AssistantResponse;
  if (response.ratio_retriever_response) return response.ratio_retriever_response;
  return isRecord((value as RatioRetrieverResponse).result) && isRecord((value as RatioRetrieverResponse).result?.ratios) ? (value as RatioRetrieverResponse) : null;
}

function asNewsSentimentResponse(value: unknown): NewsSentimentResponse | null {
  if (!isRecord(value)) return null;
  const response = value as AssistantResponse;
  if (response.news_sentiment_response) return response.news_sentiment_response;
  return isRecord((value as NewsSentimentResponse).result) && Array.isArray((value as NewsSentimentResponse).result?.articles)
    ? (value as NewsSentimentResponse)
    : null;
}

function bulletText(bullet: StructuredBullet): string {
  return [bullet.title, bullet.detail].filter(Boolean).join(' — ') || 'No detail available';
}

function periodLabel(card?: FundManagerCard): string {
  const year = card?.period?.fiscal_year;
  const quarter = card?.period?.fiscal_quarter;
  if (year && quarter) return `${quarter} FY${year} earnings call`;
  if (year) return `FY${year} earnings call`;
  return 'Earnings-call summary';
}

function toneClass(label?: string): string {
  const lower = label?.toLowerCase();
  if (lower === 'positive' || lower === 'high' || lower === 'success') return 'positive';
  if (lower === 'negative' || lower === 'low' || lower === 'risk' || lower === 'error') return 'risk';
  return 'neutral';
}

function providerLabel(provider?: string): string {
  if (!provider) return 'Unknown provider';
  const labels: Record<string, string> = {
    yfinance: 'Yahoo Finance',
    tavily_web_search: 'Web search',
    ticker_fetching_tool: 'Ticker cache/tool',
  };
  return labels[provider] ?? provider.replace(/_/g, ' ');
}

function providerClass(provider?: string): string {
  if (provider === 'yfinance') return 'positive';
  if (provider === 'tavily_web_search') return 'neutral';
  return 'neutral';
}

function impactClass(label?: string): string {
  const lower = label?.toLowerCase();
  if (lower === 'positive') return 'positive';
  if (lower === 'negative') return 'risk';
  return 'neutral';
}

function impactLabel(label?: string): string {
  if (!label) return 'Impact unavailable';
  return `${label.charAt(0).toUpperCase()}${label.slice(1)} impact`;
}

function uniqueArticleProviders(articles: NewsArticle[]): string[] {
  return Array.from(new Set(articles.map((article) => article.found_via).filter((value): value is string => Boolean(value))));
}

function errorTitle(error: string): string {
  try {
    const parsed = JSON.parse(error) as AnyRecord;
    const detail = parsed.detail;
    if (typeof detail === 'string') return detail;
    if (isRecord(detail) && typeof detail.message === 'string') return detail.message;
  } catch {
    return error;
  }
  return error;
}

export function App() {
  const [health, setHealth] = useState<unknown>(null);
  const [entrypoint, setEntrypoint] = useState<Entrypoint>('assistant');
  const [query, setQuery] = useState("Summarise Apple's latest earnings call");
  const [companyName, setCompanyName] = useState('');
  const [ticker, setTicker] = useState('');
  const [newsCount, setNewsCount] = useState('5');
  const [periodType, setPeriodType] = useState<PeriodType>('latest');
  const [fiscalYear, setFiscalYear] = useState('');
  const [fiscalQuarter, setFiscalQuarter] = useState<FiscalQuarter>('Q1');
  const [result, setResult] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isDrawerExpanded, setIsDrawerExpanded] = useState(false);
  const [isChatResultExpanded, setIsChatResultExpanded] = useState(false);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch((err: unknown) => setHealth({ status: 'unavailable', detail: String(err) }));
  }, []);

  const assistantResponse = useMemo(() => asAssistantResponse(result), [result]);
  const earningsResponse = useMemo(() => asEarningsResponse(result), [result]);
  const livePriceResponse = useMemo(() => asLivePriceResponse(result), [result]);
  const ratioRetrieverResponse = useMemo(() => asRatioRetrieverResponse(result), [result]);
  const newsSentimentResponse = useMemo(() => asNewsSentimentResponse(result), [result]);
  const cards = earningsResponse?.cards ?? [];
  const card = cards[0];
  const hasDrawerContent = Boolean(result || error);
  const healthStatus = isRecord(health) && typeof health.status === 'string' ? health.status : 'checking';

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setError(null);
    setResult(null);
    setIsChatResultExpanded(false);
    setIsDrawerExpanded(false);

    const year = fiscalYear ? Number(fiscalYear) : undefined;
    const includePeriod = periodType !== 'latest' || year !== undefined;

    try {
      const payload = {
        query: query.trim() || undefined,
        company_name: companyName.trim() || undefined,
        ticker: ticker.trim() || undefined,
        period: includePeriod
          ? {
              type: periodType,
              fiscal_year: year,
              fiscal_quarter: periodType === 'specific_quarter' ? fiscalQuarter : undefined,
            }
          : undefined,
      };

      const response = entrypoint === 'assistant'
        ? await queryAssistant({ query: query.trim() })
        : entrypoint === 'live_price'
          ? await fetchLivePrice({ ticker: ticker.trim(), company_name: companyName.trim() || undefined })
          : entrypoint === 'ratio_retriever'
            ? await fetchRatios({ ticker: ticker.trim(), company_name: companyName.trim() || undefined })
            : entrypoint === 'news_sentiment'
              ? await fetchNewsSentiment({ company_name: companyName.trim(), news_count: Number(newsCount) })
              : await summariseEarningsCall(payload);
      setResult(response);
      setIsDrawerOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setIsDrawerOpen(true);
    } finally {
      setIsSubmitting(false);
    }
  }

  async function copyJson() {
    const content = error ?? JSON.stringify(result, null, 2);
    if (content) await navigator.clipboard.writeText(content);
  }

  return (
    <main className="terminal-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <div className="brand-mark">FA</div>
          <div>
            <div className="brand-title">Financial Advisor</div>
            <div className="muted">Trading desk</div>
          </div>
        </div>

        <div className="side-block">
          <div className="side-label">ROUTING</div>
          <div className="route-toggle">
            <button className={entrypoint === 'assistant' ? 'active' : ''} onClick={() => setEntrypoint('assistant')}>Auto</button>
            <button className={entrypoint !== 'assistant' ? 'active' : ''} onClick={() => setEntrypoint('earnings')}>Direct</button>
          </div>
          <p>Auto lets the orchestrator pick tools. Direct talks to a selected specialist agent.</p>
        </div>

        <div className="side-block">
          <div className="side-label">AGENTS</div>
          <button className={`agent-item ${entrypoint === 'earnings' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => setEntrypoint('earnings')}><span>📄</span><b>Earnings</b><em>{error && entrypoint === 'earnings' ? 'Error' : 'Live'}</em></button>
          <button className={`agent-item ${entrypoint === 'live_price' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => setEntrypoint('live_price')}><span>📈</span><b>Live price</b><em>{error && entrypoint === 'live_price' ? 'Error' : 'Live'}</em></button>
          <button className={`agent-item ${entrypoint === 'ratio_retriever' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => setEntrypoint('ratio_retriever')}><span>%</span><b>Ratios</b><em>{error && entrypoint === 'ratio_retriever' ? 'Error' : 'Live'}</em></button>
          <button className={`agent-item ${entrypoint === 'news_sentiment' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => setEntrypoint('news_sentiment')}><span>📰</span><b>News</b><em>{error && entrypoint === 'news_sentiment' ? 'Error' : 'Live'}</em></button>
        </div>

        <div className="health-card">
          <div className="side-label">SYSTEM</div>
          <div className="status-dot-row"><span className={`dot ${healthStatus === 'ok' ? 'green' : 'amber'}`} />API {healthStatus}</div>
          <div className="muted">Gemini + Alpha Vantage</div>
        </div>
      </aside>

      <section className={`chat-pane ${hasDrawerContent && isDrawerOpen && !isDrawerExpanded ? 'drawer-open' : ''}`}>
        <header className="topbar">
          <h1>New conversation</h1>
          <span className="model-pill">Gemini Flash Lite</span>
        </header>

        <div className="conversation">
          <div className="user-bubble">{query || 'Ask anything about an earnings call.'}</div>

          {assistantResponse?.message && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label blue"><span />Orchestrator</div>
              <p>{assistantResponse.message}</p>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {assistantResponse?.follow_up_question && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label blue"><span />Orchestrator</div>
              <p>{assistantResponse.follow_up_question}</p>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {card && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label green"><span />Earnings Summariser</div>
              <p>Done. The summary card is ready in the result slider.</p>
              <div className="chips">
                <span>{entrypoint === 'assistant' ? 'Auto-routed' : 'Direct'}</span>
                <span>{earningsResponse?.status ?? 'success'}</span>
                <span>{cards.length} card{cards.length === 1 ? '' : 's'}</span>
              </div>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {livePriceResponse?.result && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label green"><span />Live Price</div>
              <p>{livePriceResponse.message ?? 'Latest price is ready in the result slider.'}</p>
              <div className="chips">
                <span>{entrypoint === 'assistant' ? 'Auto-routed' : 'Direct'}</span>
                <span>{livePriceResponse.status ?? 'success'}</span>
                <span>{livePriceResponse.result.ticker}</span>
              </div>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {ratioRetrieverResponse?.result && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label green"><span />Ratio Retriever</div>
              <p>{ratioRetrieverResponse.message ?? 'Latest annual ratios are ready in the result slider.'}</p>
              <div className="chips">
                <span>{entrypoint === 'assistant' ? 'Auto-routed' : 'Direct'}</span>
                <span>{ratioRetrieverResponse.status ?? 'success'}</span>
                <span>{ratioRetrieverResponse.result.ticker}</span>
              </div>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {newsSentimentResponse?.result && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label green"><span />News Sentiment</div>
              <p>{newsSentimentResponse.message ?? 'Live news quality results are ready in the result slider.'}</p>
              <div className="chips">
                <span>{entrypoint === 'assistant' ? 'Auto-routed' : 'Direct'}</span>
                <span>{newsSentimentResponse.status ?? 'success'}</span>
                <span>{newsSentimentResponse.result.ticker}</span>
                <span>{newsSentimentResponse.result.articles?.length ?? 0}/{newsSentimentResponse.result.requested_news_count ?? 5} news</span>
                <span className={`status-pill ${impactClass(newsSentimentResponse.result.overall_impact?.label)}`}>{impactLabel(newsSentimentResponse.result.overall_impact?.label)}</span>
                <span>cache: {newsSentimentResponse.result.ticker_cache_status ?? 'unknown'}</span>
              </div>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {!result && !error && (
            <div className="assistant-message">
              <div className="message-label blue"><span />Orchestrator</div>
              <p>Ask for an earnings-call summary, latest stock price, or latest annual ratios and I will route it to the right tool.</p>
            </div>
          )}

          {error && (
            <div className={`assistant-message error-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label red"><span />Error</div>
              <p>I couldn't complete the request. Open the result slider to see details.</p>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}
        </div>

        <form className="composer-area" onSubmit={handleSubmit}>
          {entrypoint === 'earnings' && (
            <div className="direct-fields">
              <input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Company" />
              <input value={ticker} onChange={(event) => setTicker(event.target.value.toUpperCase())} placeholder="Ticker" />
              <select value={periodType} onChange={(event) => setPeriodType(event.target.value as PeriodType)}>
                {periodTypes.map((type) => <option key={type} value={type}>{type}</option>)}
              </select>
              <input value={fiscalYear} onChange={(event) => setFiscalYear(event.target.value)} placeholder="Year" inputMode="numeric" />
              <select value={fiscalQuarter} onChange={(event) => setFiscalQuarter(event.target.value as FiscalQuarter)} disabled={periodType !== 'specific_quarter'}>
                {fiscalQuarters.map((quarter) => <option key={quarter} value={quarter}>{quarter}</option>)}
              </select>
            </div>
          )}
          {entrypoint === 'live_price' && (
            <div className="direct-fields live-price-fields">
              <input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Company name optional" />
              <input value={ticker} onChange={(event) => setTicker(event.target.value.toUpperCase())} placeholder="Ticker required" required />
            </div>
          )}
          {entrypoint === 'ratio_retriever' && (
            <div className="direct-fields live-price-fields">
              <input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Company name optional" />
              <input value={ticker} onChange={(event) => setTicker(event.target.value.toUpperCase())} placeholder="Ticker required" required />
            </div>
          )}
          {entrypoint === 'news_sentiment' && (
            <div className="direct-fields news-fields">
              <input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Company name required, e.g. Apple" required />
              <input value={newsCount} onChange={(event) => setNewsCount(event.target.value)} placeholder="News count, max 10" type="number" min="1" max="10" required />
            </div>
          )}
          <div className="composer">
            <input
              aria-label="Message the orchestrator"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
                  placeholder="Ask anything, for example: latest price for Apple or earnings summary for Microsoft"
            />
            <button type="submit" disabled={isSubmitting} aria-label="Send message">
              {isSubmitting ? '…' : '➜'}
            </button>
          </div>
        </form>
      </section>

      {hasDrawerContent && !isDrawerExpanded && (
        <button
          className={`drawer-toggle ${isDrawerOpen ? 'open' : ''}`}
          onClick={() => {
            setIsDrawerOpen((value) => !value);
            if (isDrawerOpen) setIsDrawerExpanded(false);
          }}
          aria-label={isDrawerOpen ? 'Collapse result slider' : 'Expand result slider'}
        >
          {isDrawerOpen ? '›' : '‹'}
        </button>
      )}

      {hasDrawerContent && (
        <ResultDrawer
          isOpen={isDrawerOpen}
          isExpanded={isDrawerExpanded}
          onToggleExpanded={() => setIsDrawerExpanded((value) => !value)}
          onClose={() => {
            setIsDrawerOpen(false);
            setIsDrawerExpanded(false);
          }}
          error={error}
          result={result}
          card={card}
          earningsResponse={earningsResponse}
          livePriceResponse={livePriceResponse}
          ratioRetrieverResponse={ratioRetrieverResponse}
          newsSentimentResponse={newsSentimentResponse}
          onCopy={copyJson}
        />
      )}
    </main>
  );
}

function ResultDrawer({
  isOpen,
  isExpanded,
  onToggleExpanded,
  onClose,
  error,
  result,
  card,
  earningsResponse,
  livePriceResponse,
  ratioRetrieverResponse,
  newsSentimentResponse,
  onCopy,
}: {
  isOpen: boolean;
  isExpanded: boolean;
  onToggleExpanded: () => void;
  onClose: () => void;
  error: string | null;
  result: unknown;
  card?: FundManagerCard;
  earningsResponse: EarningsResponse | null;
  livePriceResponse: LivePriceResponse | null;
  ratioRetrieverResponse: RatioRetrieverResponse | null;
  newsSentimentResponse: NewsSentimentResponse | null;
  onCopy: () => void;
}) {
  return (
    <aside className={`result-drawer ${isOpen ? 'open' : ''} ${isExpanded ? 'expanded' : ''}`} aria-label="Result details">
      <div className="summary-card">
        <div className="drawer-control-row">
          <span>{isExpanded ? 'Full-page result view' : 'Result slider'}</span>
          <div>
            <button type="button" onClick={onToggleExpanded} aria-label={isExpanded ? 'Return result slider to side view' : 'Expand result slider over chat'}>
              {isExpanded ? 'Side view' : 'Full page'}
            </button>
            <button type="button" className="ghost-button" onClick={onClose} aria-label="Close result slider">Close</button>
          </div>
        </div>
        {error ? (
          <ErrorDetails error={error} onCopy={onCopy} />
        ) : (
          <SuccessDetails result={result} card={card} earningsResponse={earningsResponse} livePriceResponse={livePriceResponse} ratioRetrieverResponse={ratioRetrieverResponse} newsSentimentResponse={newsSentimentResponse} onCopy={onCopy} />
        )}
      </div>
    </aside>
  );
}

function SuccessDetails({
  result,
  card,
  earningsResponse,
  livePriceResponse,
  ratioRetrieverResponse,
  newsSentimentResponse,
  onCopy,
}: {
  result: unknown;
  card?: FundManagerCard;
  earningsResponse: EarningsResponse | null;
  livePriceResponse: LivePriceResponse | null;
  ratioRetrieverResponse: RatioRetrieverResponse | null;
  newsSentimentResponse: NewsSentimentResponse | null;
  onCopy: () => void;
}) {
  if (livePriceResponse?.result) {
    return <LivePriceDetails response={livePriceResponse} onCopy={onCopy} />;
  }

  if (ratioRetrieverResponse?.result) {
    return <RatioRetrieverDetails response={ratioRetrieverResponse} onCopy={onCopy} />;
  }

  if (newsSentimentResponse?.result) {
    return <NewsSentimentDetails response={newsSentimentResponse} onCopy={onCopy} />;
  }

  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>{card?.company ?? 'Assistant response'}</h2>
            <span className="ticker-pill">{card?.ticker ?? 'CHAT'}</span>
          </div>
          <div className="muted">{card ? periodLabel(card) : 'Common assistant result'}</div>
        </div>
        <span className={`status-pill ${toneClass(earningsResponse?.status ?? 'success')}`}>{earningsResponse?.status ?? 'Success'}</span>
      </div>

      {card ? (
        <div className="single-view">
          <section className="detail-block hero-block">
            <div className="section-label">HEADLINE</div>
            <h3>{card.headline ?? 'Summary generated'}</h3>
            <p>{card.executive_summary ?? 'No executive summary returned.'}</p>
            <div className="pill-row">
              <span className={`status-pill ${toneClass(card.management_tone?.label)}`}>Tone: {card.management_tone?.label ?? 'Unknown'}</span>
              <span className={`status-pill ${toneClass(card.confidence?.label)}`}>Confidence: {card.confidence?.label ?? 'Unknown'}</span>
            </div>
          </section>

          <BulletList title="FINANCIAL HIGHLIGHTS" items={card.financial_highlights ?? []} color="green" />
          <BulletList title="BUSINESS PERFORMANCE" items={card.business_performance ?? []} color="green" />
          <BulletList title="GUIDANCE" items={card.guidance ?? []} color="green" />
          <BulletList title="FUND MANAGER TAKEAWAYS" items={card.fund_manager_takeaways ?? []} color="green" />
          <BulletList title="RISKS AND HEADWINDS" items={card.risks_and_headwinds ?? []} color="red" />
          <BulletList title="RED FLAGS" items={card.red_flags ?? []} color="red" />
          <EvidenceList evidence={card.evidence ?? []} />
          <ResponseMeta earningsResponse={earningsResponse} />
        </div>
      ) : (
        <div className="single-view">
          <section className="detail-block hero-block">
            <div className="section-label">ASSISTANT RESPONSE</div>
            <pre>{JSON.stringify(result, null, 2)}</pre>
          </section>
        </div>
      )}

      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <span>Verify against the transcript before relying on it.</span>
      </footer>
    </>
  );
}

function LivePriceDetails({ response, onCopy }: { response: LivePriceResponse; onCopy: () => void }) {
  const latest = response.result;
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>{latest?.company ?? latest?.ticker ?? 'Live price'}</h2>
            <span className="ticker-pill">{latest?.ticker ?? 'PRICE'}</span>
          </div>
          <div className="muted">Latest stock price</div>
        </div>
        <span className={`status-pill ${toneClass(response.status ?? 'success')}`}>{response.status ?? 'Success'}</span>
      </div>

      <div className="single-view">
        <section className="detail-block hero-block price-block">
          <div className="section-label">LATEST PRICE</div>
          <h3>{latest?.price?.value?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) ?? 'N/A'} {latest?.price?.currency ?? ''}</h3>
          <p>{response.message ?? 'Latest price returned.'}</p>
          <div className="pill-row">
            <span className="status-pill neutral">Exchange: {latest?.market?.exchange ?? 'Unknown'}</span>
            <span className="status-pill neutral">Market: {latest?.market?.market_state ?? 'unknown'}</span>
            <span className="status-pill neutral">Source: {latest?.source ?? 'unknown'}</span>
          </div>
        </section>

        <section className="detail-block technical-block">
          <div className="section-label">TECHNICAL DETAILS</div>
          <pre>{JSON.stringify(response, null, 2)}</pre>
        </section>
      </div>

      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <span>Prices can be delayed depending on the provider.</span>
      </footer>
    </>
  );
}

function NewsSentimentDetails({ response, onCopy }: { response: NewsSentimentResponse; onCopy: () => void }) {
  const preview = response.result;
  const articles = preview?.articles ?? [];
  const providers = uniqueArticleProviders(articles);
  const yfinanceAccepted = articles.filter((article) => article.found_via === 'yfinance').length;
  const webSearchAccepted = articles.filter((article) => article.found_via === 'tavily_web_search').length;
  const fetchTrace = response.provider_trace?.filter((item) => item.action?.startsWith('fetch_news_round_')) ?? [];
  const roundOneTrace = fetchTrace.find((item) => item.action === 'fetch_news_round_1');
  const roundTwoTrace = fetchTrace.find((item) => item.action === 'fetch_news_round_2');
  const failureTrace = response.provider_trace?.filter((item) => item.status === 'error') ?? [];
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>{preview?.company_name ?? 'News sentiment preview'}</h2>
            <span className="ticker-pill">{preview?.ticker ?? 'NEWS'}</span>
          </div>
          <div className="muted">Hybrid news quality gate · {articles.length}/{preview?.requested_news_count ?? articles.length} accepted · {preview?.rounds_completed ?? 0}/{preview?.max_rounds ?? 2} rounds</div>
        </div>
        <span className={`status-pill ${toneClass(response.status ?? 'success')}`}>{response.status ?? 'Success'}</span>
      </div>

      <div className="single-view">
        <section className="detail-block hero-block">
          <div className="section-label">QUALITY GATE</div>
          <h3>{response.message ?? 'Live news quality gate finished.'}</h3>
          <div className="pill-row">
            <span className="status-pill neutral">Requested: {preview?.requested_news_count ?? articles.length}</span>
            <span className="status-pill neutral">Accepted: {preview?.accepted_count ?? articles.length}</span>
            <span className="status-pill neutral">Rejected: {preview?.rejected_count ?? 0}</span>
            <span className="status-pill neutral">Rounds: {preview?.rounds_completed ?? 0}/{preview?.max_rounds ?? 2}</span>
            <span className="status-pill neutral">Ticker source: {preview?.ticker_source ?? 'unknown'}</span>
            <span className="status-pill neutral">News providers: {providers.length ? providers.map(providerLabel).join(', ') : 'none'}</span>
            <span className={`status-pill ${impactClass(preview?.overall_impact?.label)}`}>Overall: {impactLabel(preview?.overall_impact?.label)}</span>
            <span className="status-pill neutral">Cache: {preview?.ticker_cache_status ?? 'unknown'}</span>
          </div>
        </section>

        <section className="detail-block impact-block">
          <div className="section-label">MARKET IMPACT</div>
          {preview?.overall_impact ? (
            <>
              <div className="impact-headline">
                <span className={`status-pill ${impactClass(preview.overall_impact.label)}`}>{impactLabel(preview.overall_impact.label)}</span>
                <span className="muted">Confidence: {preview.overall_impact.confidence !== undefined ? preview.overall_impact.confidence.toFixed(2) : 'unknown'}</span>
              </div>
              <p>{preview.overall_impact.rationale ?? 'No rationale returned.'}</p>
            </>
          ) : (
            <p>Market impact is unavailable because no qualifying articles passed the quality gate.</p>
          )}
        </section>

        <section className="detail-block">
          <div className="section-label">HYBRID RETRIEVAL TRACE</div>
          <div className="provider-trace-grid">
            <div className="provider-trace-card">
              <b>Round 1 · Yahoo Finance</b>
              <span>{roundOneTrace?.detail ?? 'Not run yet.'}</span>
            </div>
            <div className={`provider-trace-card ${roundTwoTrace ? '' : 'muted-card'}`}>
              <b>Round 2 · Web search</b>
              <span>{roundTwoTrace?.detail ?? (preview?.accepted_count ?? 0) >= (preview?.requested_news_count ?? 0) ? 'Skipped because Round 1 met the requested count.' : 'Not run.'}</span>
            </div>
          </div>
          <div className="provider-summary-row">
            <span className="status-pill positive">Yahoo Finance accepted: {yfinanceAccepted}</span>
            <span className="status-pill neutral">Web search accepted: {webSearchAccepted}</span>
            {failureTrace.length > 0 && <span className="status-pill risk">Provider/evaluator failure: {failureTrace.length}</span>}
          </div>
        </section>

        {response.warnings && response.warnings.length > 0 && (
          <section className="detail-block">
            <div className="section-label">WARNINGS</div>
            <ul className="warning-list">
              {response.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}
            </ul>
          </section>
        )}

        <section className="detail-block">
          <div className="section-label">ACCEPTED NEWS</div>
          <div className="bullet-section">
            {articles.length === 0 && <p>No qualifying news passed the quality gate. Market impact is unavailable until qualifying evidence exists.</p>}
            {articles.map((article, index) => (
              <div className="bullet-row" key={`${article.url ?? article.title}-${index}`}>
                <span className="green" />
                <div>
                  <b>{article.title ?? 'News article'}</b>
                  <p>{article.summary ?? 'No summary returned.'}</p>
                  <div className="article-meta-row">
                    <span>{article.source ?? 'Unknown source'}</span>
                    {article.found_via && <span className={`status-pill ${providerClass(article.found_via)}`}>Found via: {providerLabel(article.found_via)}</span>}
                    {article.published_at && <span>{article.published_at}</span>}
                    {article.quality?.score !== undefined && <span>Quality: {article.quality.score.toFixed(2)}</span>}
                  </div>
                  {article.impact && (
                    <div className="article-impact">
                      <span className={`status-pill ${impactClass(article.impact.label)}`}>{impactLabel(article.impact.label)}</span>
                      <p>{article.impact.rationale ?? 'No impact rationale returned.'}</p>
                    </div>
                  )}
                  {article.quality?.rationale && <p><b>Quality rationale:</b> {article.quality.rationale}</p>}
                  {article.url && <a href={article.url} target="_blank" rel="noreferrer">Open article</a>}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="detail-block technical-block">
          <div className="section-label">TECHNICAL DETAILS</div>
          <pre>{JSON.stringify(response, null, 2)}</pre>
        </section>
      </div>

      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <span>Market impact is qualitative, not a price forecast.</span>
      </footer>
    </>
  );
}

function RatioRetrieverDetails({ response, onCopy }: { response: RatioRetrieverResponse; onCopy: () => void }) {
  const result = response.result;
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>{result?.company ?? result?.ticker ?? 'Ratio retriever'}</h2>
            <span className="ticker-pill">{result?.ticker ?? 'RATIO'}</span>
          </div>
          <div className="muted">Latest annual ratios{result?.period?.fiscal_year ? ` · FY${result.period.fiscal_year}` : ''}</div>
        </div>
        <span className={`status-pill ${toneClass(response.status ?? 'success')}`}>{response.status ?? 'Success'}</span>
      </div>

      <div className="single-view">
        <section className="detail-block hero-block">
          <div className="section-label">RATIO SUMMARY</div>
          <h3>{response.message ?? 'Latest annual ratios returned.'}</h3>
          <div className="pill-row">
            <span className="status-pill neutral">Period: {result?.period?.type ?? 'annual'}</span>
            <span className="status-pill neutral">Date: {result?.period?.date ?? 'Unknown'}</span>
            <span className="status-pill neutral">Source: {result?.source ?? 'unknown'}</span>
          </div>
        </section>

        <RatioSection title="PROFITABILITY" values={result?.ratios?.profitability} />
        <RatioSection title="VALUATION" values={result?.ratios?.valuation} />
        <RatioSection title="LIQUIDITY" values={result?.ratios?.liquidity} />

        <section className="detail-block technical-block">
          <div className="section-label">TECHNICAL DETAILS</div>
          <pre>{JSON.stringify(response, null, 2)}</pre>
        </section>
      </div>

      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <span>Ratios use the latest annual provider data available.</span>
      </footer>
    </>
  );
}

function RatioSection({ title, values }: { title: string; values?: Record<string, number | null | undefined> }) {
  const entries = Object.entries(values ?? {});
  if (!entries.length) return null;
  return (
    <section className="detail-block">
      <div className="section-label">{title}</div>
      <div className="bullet-section">
        {entries.map(([key, value]) => (
          <div className="bullet-row" key={key}>
            <span className="green" />
            <div><b>{formatRatioLabel(key)}:</b> {formatRatioValue(key, value)}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

function formatRatioLabel(key: string): string {
  return key.split('_').map((part) => part.toUpperCase()).join(' ');
}

function formatRatioValue(key: string, value: number | null | undefined): string {
  if (value === null || value === undefined) return 'N/A';
  if (key.includes('margin') || key.includes('return') || key.endsWith('ratio')) {
    return value.toLocaleString(undefined, { maximumFractionDigits: 4 });
  }
  return value.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function ErrorDetails({ error, onCopy }: { error: string; onCopy: () => void }) {
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>Request failed</h2>
            <span className="ticker-pill error-code">ERR</span>
          </div>
          <div className="muted">The assistant could not complete this request.</div>
        </div>
        <span className="status-pill risk">Failed</span>
      </div>

      <div className="single-view">
        <section className="detail-block error-block">
          <div className="error-icon">!</div>
          <div>
            <div className="section-label">ERROR DETAILS</div>
            <h3>{errorTitle(error)}</h3>
            <p>Check the company, fiscal year, fiscal quarter, provider limits, or backend logs and retry.</p>
          </div>
        </section>

        <section className="detail-block">
          <div className="section-label">WHAT YOU CAN TRY</div>
          <ol className="try-list">
            <li>Check the fiscal quarter and fiscal year.</li>
            <li>Try the latest available quarter.</li>
            <li>Retry if the data provider is rate-limited or temporarily unavailable.</li>
          </ol>
        </section>

        <section className="detail-block technical-block">
          <div className="section-label">TECHNICAL DETAILS</div>
          <pre>{error}</pre>
        </section>
      </div>

      <footer className="summary-actions">
        <button onClick={onCopy}>Copy error</button>
        <span>Nothing was saved.</span>
      </footer>
    </>
  );
}

function ResponseMeta({ earningsResponse }: { earningsResponse: EarningsResponse | null }) {
  const hasMeta = Boolean(
    earningsResponse?.warnings?.length
    || earningsResponse?.missing_transcripts?.length
    || earningsResponse?.provider_trace?.length,
  );
  if (!hasMeta) return null;
  return (
    <section className="detail-block technical-block">
      <div className="section-label">TECHNICAL DETAILS</div>
      <pre>{JSON.stringify({
        request_id: earningsResponse?.request_id,
        warnings: earningsResponse?.warnings,
        missing_transcripts: earningsResponse?.missing_transcripts,
        provider_trace: earningsResponse?.provider_trace,
      }, null, 2)}</pre>
    </section>
  );
}

function EvidenceList({ evidence }: { evidence: EvidenceItem[] }) {
  if (!evidence.length) return null;
  return (
    <section className="detail-block">
      <div className="section-label">EVIDENCE</div>
      <div className="evidence-list">
        {evidence.map((item, index) => (
          <div className="evidence-row" key={item.id ?? index}>
            <b>{item.id ?? `ev_${index + 1}`}</b>
            <p>{item.evidence_quote ?? item.claim ?? 'No quote returned.'}</p>
            <span>{[item.speaker, item.approx_location].filter(Boolean).join(' · ')}</span>
          </div>
        ))}
      </div>
    </section>
  );
}

function BulletList({ title, items, color }: { title: string; items: StructuredBullet[]; color: 'green' | 'red' }) {
  if (!items.length) return null;
  return (
    <section className="detail-block">
      <div className="section-label">{title}</div>
      <div className="bullet-section">
        {items.map((item, index) => (
          <div className="bullet-row" key={`${item.title}-${index}`}>
            <span className={color} />
            <div>{bulletText(item)}</div>
          </div>
        ))}
      </div>
    </section>
  );
}
