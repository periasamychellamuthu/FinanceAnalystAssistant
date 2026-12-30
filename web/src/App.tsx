import { Dispatch, FormEvent, SetStateAction, useEffect, useMemo, useState } from 'react';
import {
  fetchHealth,
  fetchLivePrice,
  fetchNewsSentiment,
  fetchRatios,
  acceptRebalancingBaseline,
  chatRebalancingAssistant,
  clearRebalancingMemory,
  copyCurrentToRebalancingDraft,
  discardRebalancingDraft,
  getRebalancingDraft,
  markRebalancingDraftExecuted,
  rememberRebalancingAnalysis,
  saveRebalancingDraft,
  FiscalQuarter,
  PeriodType,
  RebalancingBaselinePayload,
  RebalancingChatTurn,
  RebalancingClientId,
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
const rebalancingClients: { id: RebalancingClientId; label: string }[] = [
  { id: 'client_alpha', label: 'Client Alpha' },
  { id: 'client_bravo', label: 'Client Bravo' },
  { id: 'client_charlie', label: 'Client Charlie' },
  { id: 'client_delta', label: 'Client Delta' },
  { id: 'client_echo', label: 'Client Echo' },
];
type Entrypoint = 'assistant' | 'earnings' | 'live_price' | 'ratio_retriever' | 'news_sentiment' | 'rebalancing';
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

interface ErrorInfo {
  code: string;
  message: string;
  retryable: boolean;
}

// Standard response shape for migrated agents; only `data` differs per agent.
interface AgentEnvelope<T> {
  request_id: string;
  agent: string;
  status: 'success' | 'needs_input' | 'error';
  message: string;
  data?: T | null;
  warnings?: string[];
  error?: ErrorInfo | null;
}

interface RatioData {
  company?: string | null;
  ticker: string;
  fiscal_year?: number | null;
  period_date?: string | null;
  source: string;
  [ratio: string]: string | number | null | undefined;
}

type RatioRetrieverResponse = AgentEnvelope<RatioData>;

const RATIO_SECTIONS: { title: string; fields: string[] }[] = [
  { title: 'PROFITABILITY', fields: ['gross_margin', 'operating_margin', 'net_profit_margin', 'return_on_assets', 'return_on_equity'] },
  { title: 'VALUATION', fields: ['price_to_earnings', 'price_to_book', 'price_to_cash_flow', 'ev_to_ebitda', 'ev_to_sales'] },
  { title: 'LIQUIDITY', fields: ['current_ratio', 'quick_ratio', 'cash_ratio', 'working_capital'] },
];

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

interface NormalizedHoldingView {
  company_name?: string;
  resolved_company_name?: string | null;
  ticker?: string;
  ticker_source?: string;
  ticker_cache_status?: string | null;
  shares?: string | number;
  price_cents?: number;
  market_value_cents?: number;
  sector?: string;
  current_weight_bps?: number;
}

interface NormalizedSectorWeightView {
  sector?: string;
  market_value_cents?: number;
  current_weight_bps?: number;
  target_weight_bps?: number | null;
}

interface RebalancingBaselineView {
  portfolio_name?: string;
  currency?: string;
  total_portfolio_value_cents?: number;
  cash_cents?: number;
  cash_weight_bps?: number;
  holdings?: NormalizedHoldingView[];
  sector_weights?: NormalizedSectorWeightView[];
  wishlist_tickers?: string[];
  macro_flags?: string[];
  short_term_liquidity_need?: string | null;
  weight_total_bps?: number;
  // Hard constraints
  max_sector_weight_bps?: number | null;
  min_defensive_sector_weight_bps?: number | null;
  max_single_ticker_weight_bps?: number | null;
  liquidity_bucket_cents?: number | null;
  defensive_sectors?: string[];
}

interface RebalancingDeltaView {
  allocation_name?: string;
  allocation_type?: 'sector' | 'cash';
  current_value_cents?: number;
  target_value_cents?: number | null;
  delta_value_cents?: number | null;
  current_weight_bps?: number;
  target_weight_bps?: number | null;
  delta_to_target_bps?: number | null;
}

interface PolicyBreachView {
  code?: string;
  subject?: string;
  current_weight_bps?: number | null;
  limit_weight_bps?: number | null;
  required_weight_bps?: number | null;
  breach_weight_bps?: number | null;
  current_value_cents?: number | null;
  required_value_cents?: number | null;
  breach_value_cents?: number | null;
  message?: string;
}

interface RebalanceTradeStepView {
  action?: 'buy' | 'sell' | 'hold';
  allocation_name?: string;
  ticker?: string | null;
  company_name?: string | null;
  target_trade_value_cents?: number;
  estimated_shares?: number | null;
  price_cents?: number | null;
  whole_share_value_cents?: number | null;
  residual_cash_cents?: number;
  rationale?: string;
}

interface RebalancingAnalysisView {
  // Diagnosis
  analysis_status?: 'clear' | 'breaches_found';
  current_allocation_weight_total_bps?: number;
  target_allocation_weight_total_bps?: number | null;
  delta_weight_total_bps?: number | null;
  deltas?: RebalancingDeltaView[];
  policy_breaches?: PolicyBreachView[];
  breach_count?: number;
  // Proposal
  proposal_status?: 'ready' | 'blocked' | 'not_available';
  proposal_objective?: string;
  trade_steps?: RebalanceTradeStepView[];
  blocked_reasons?: string[];
  residual_cash_cents?: number;
  proposal_assumptions?: string[];
}

interface BaselineData {
  baseline: RebalancingBaselineView;
  analysis: RebalancingAnalysisView;
  assumptions?: string[];
}

interface ChatData extends BaselineData {
  remembered_guidance?: string[];
  draft?: AnyRecord | null;
  applied_changes?: string[];
}

type RebalancingBaselineResponse = AgentEnvelope<BaselineData>;
type RebalancingChatResponse = AgentEnvelope<ChatData>;
type RebalancingRememberResponse = AgentEnvelope<Record<string, never>>;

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
  return value.agent === 'ratio_retriever' ? (value as unknown as RatioRetrieverResponse) : null;
}

function asNewsSentimentResponse(value: unknown): NewsSentimentResponse | null {
  if (!isRecord(value)) return null;
  const response = value as AssistantResponse;
  if (response.news_sentiment_response) return response.news_sentiment_response;
  return isRecord((value as NewsSentimentResponse).result) && Array.isArray((value as NewsSentimentResponse).result?.articles)
    ? (value as NewsSentimentResponse)
    : null;
}

// Rebalancing endpoints share agent="rebalancing_assistant"; the shape of `data` tells them apart.
function asRebalancingEnvelope(value: unknown): AgentEnvelope<AnyRecord> | null {
  return isRecord(value) && value.agent === 'rebalancing_assistant' ? (value as unknown as AgentEnvelope<AnyRecord>) : null;
}

function asRebalancingBaselineResponse(value: unknown): RebalancingBaselineResponse | null {
  const response = asRebalancingEnvelope(value);
  return response?.data && 'baseline' in response.data && !('remembered_guidance' in response.data) ? (response as unknown as RebalancingBaselineResponse) : null;
}

// Chat failures carry no data; these codes mark the envelope as a chat reply.
const CHAT_ERROR_CODES = new Set(['draft_required', 'edit_rejected', 'edit_invalid', 'unknown_holding', 'chat_edit_unavailable', 'assistant_unavailable']);

function asRebalancingChatResponse(value: unknown): RebalancingChatResponse | null {
  const response = asRebalancingEnvelope(value);
  if (!response) return null;
  const isChat = (response.data && 'remembered_guidance' in response.data) || CHAT_ERROR_CODES.has(response.error?.code ?? '');
  return isChat ? (response as unknown as RebalancingChatResponse) : null;
}

function asRebalancingRememberResponse(value: unknown): RebalancingRememberResponse | null {
  const response = asRebalancingEnvelope(value);
  if (!response || asRebalancingChatResponse(value)) return null;
  return response.data && Object.keys(response.data).length ? null : (response as unknown as RebalancingRememberResponse);
}

function canRunRebalancingForm(form: RebalancingBaselinePayload): boolean {
  return Boolean(
    form.portfolio_name.trim()
      && form.total_portfolio_value.trim()
      && form.holdings.length
      && form.holdings.every((holding) => holding.company_name.trim() && holding.shares.trim() && holding.price.trim() && holding.market_value.trim() && holding.sector.trim()),
  );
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

function dollarsFromCents(cents?: number | null): string {
  if (typeof cents !== 'number') return '—';
  return `$${(cents / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function percentFromBps(bps?: number | null): string {
  if (typeof bps !== 'number') return '—';
  return `${(bps / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`;
}

function signedPercentFromBps(bps?: number | null): string {
  if (typeof bps !== 'number') return '—';
  const sign = bps > 0 ? '+' : '';
  return `${sign}${percentFromBps(bps)}`;
}

function signedDollarsFromCents(cents?: number | null): string {
  if (typeof cents !== 'number') return '—';
  const sign = cents > 0 ? '+' : '';
  return `${sign}${dollarsFromCents(cents)}`;
}

function splitCsv(value: string): string[] {
  return value.split(',').map((item) => item.trim()).filter(Boolean);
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

function cleanAssistantText(value?: string | null): string | undefined {
  if (!value) return undefined;
  const trimmed = value.trim();
  if (!trimmed) return undefined;

  try {
    const jsonLike = trimmed.replace(/'/g, '"');
    const parsed = JSON.parse(jsonLike) as unknown;
    if (Array.isArray(parsed)) {
      const parts = parsed
        .map((item) => (isRecord(item) && typeof item.text === 'string' ? item.text.trim() : ''))
        .filter(Boolean);
      if (parts.length) return parts.join('\n\n');
    }
  } catch {
    // Keep normal text untouched. This fallback only cleans accidental provider text-block strings.
  }

  return trimmed;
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
  const [rebalancingBaseline, setRebalancingBaseline] = useState<RebalancingBaselineResponse | null>(null);
  const [hasRebalancingChatTurn, setHasRebalancingChatTurn] = useState(false);
  // Rebalancing chat transcript (client-side); the last 10 turns are sent with each message.
  const [rebalancingChat, setRebalancingChat] = useState<RebalancingChatTurn[]>([]);
  const [lastRebalancingChanges, setLastRebalancingChanges] = useState<string[]>([]);
  // Draft fields changed by the last chat edit, highlighted in the Planned Investment form.
  const [changedDraftFields, setChangedDraftFields] = useState<Set<string>>(new Set());
  // Planned Investment draft for the selected client; null means "no draft yet".
  const [plannedForm, setPlannedForm] = useState<RebalancingBaselinePayload | null>(null);
  const [rebalancingForm, setRebalancingForm] = useState<RebalancingBaselinePayload>({
    client_id: 'client_alpha',
    portfolio_name: 'Client Growth Portfolio',
    currency: 'USD',
    total_portfolio_value: '100000.00',
    cash_amount: '5000.00',
    holdings: [
      { company_name: 'Apple', shares: '100', price: '150.00', market_value: '15000.00', sector: 'Technology' },
      { company_name: 'Microsoft', shares: '200', price: '200.00', market_value: '40000.00', sector: 'Technology' },
      { company_name: 'Johnson & Johnson', shares: '400', price: '100.00', market_value: '40000.00', sector: 'Healthcare' },
    ],
    target_sector_weights: [
      { sector: 'Technology', weight_percent: '55' },
      { sector: 'Healthcare', weight_percent: '40' },
      { sector: 'Cash', weight_percent: '5' },
    ],
    wishlist_tickers: ['VTI', 'SCHD'],
    max_sector_weight_percent: '60',
    min_defensive_sector_weight_percent: '25',
    max_single_ticker_weight_percent: '45',
    liquidity_bucket_amount: '5000.00',
    defensive_sectors: ['Healthcare', 'Utilities'],
    macro_flags: ['higher rates', 'risk-off'],
    short_term_liquidity_need: 'Client needs $5,000 available within 90 days.',
  });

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
  const rebalancingResponse = useMemo(() => asRebalancingBaselineResponse(result), [result]);
  const rebalancingChatResponse = useMemo(() => asRebalancingChatResponse(result), [result]);
  const rebalancingRememberResponse = useMemo(() => asRebalancingRememberResponse(result), [result]);
  const cards = earningsResponse?.cards ?? [];
  const card = cards[0];
  const hasStructuredResult = Boolean(card || livePriceResponse?.result || ratioRetrieverResponse?.data || newsSentimentResponse?.result || rebalancingResponse?.data || rebalancingChatResponse?.data || rebalancingRememberResponse);
  const hasDirectForm = entrypoint !== 'assistant' && !result && !error;
  const hasDrawerContent = Boolean(error || hasStructuredResult || hasDirectForm);
  const healthStatus = isRecord(health) && typeof health.status === 'string' ? health.status : 'checking';
  // Only the general assistant tab shows the Orchestrator bubble; agent envelopes also carry `message`.
  const assistantMessage = entrypoint === 'assistant' ? cleanAssistantText(assistantResponse?.message) : undefined;
  const assistantFollowUp = cleanAssistantText(assistantResponse?.follow_up_question);
  const showFollowUp = Boolean(assistantFollowUp && assistantFollowUp !== assistantMessage);

  function selectEntrypoint(nextEntrypoint: Entrypoint) {
    setEntrypoint(nextEntrypoint);
    setError(null);
    setResult(null);
    setIsChatResultExpanded(false);
    setIsDrawerExpanded(false);
    setIsDrawerOpen(nextEntrypoint !== 'assistant');
  }

  useEffect(() => {
    if (entrypoint !== 'rebalancing') return;
    getRebalancingDraft(rebalancingForm.client_id)
      .then((response) => setPlannedForm(draftFromResponse(response)))
      .catch(() => setPlannedForm(null));
    setRebalancingChat([]);
    setLastRebalancingChanges([]);
    setChangedDraftFields(new Set());
  }, [entrypoint, rebalancingForm.client_id]);

  async function runRebalancingAction(action: () => Promise<void>) {
    setIsSubmitting(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setIsDrawerOpen(true);
    } finally {
      setIsSubmitting(false);
    }
  }

  // Saving Current Investment (form or Mark as executed) clears the Planned Investment on the backend too.
  function applyAcceptedCurrent(response: unknown, form: RebalancingBaselinePayload) {
    const accepted = asRebalancingBaselineResponse(response);
    if (!accepted?.data) return;
    setRebalancingBaseline(accepted);
    setHasRebalancingChatTurn(false);
    setPlannedForm(null);
    setRebalancingForm({ ...form, holdings: withResolvedTickers(form.holdings, accepted.data.baseline.holdings) });
  }

  const rebalancingWorkspace: RebalancingWorkspaceProps = {
    currentForm: rebalancingForm,
    setCurrentForm: setRebalancingForm,
    plannedForm,
    setPlannedForm,
    changedDraftFields,
    hasCurrent: Boolean(rebalancingBaseline),
    isSubmitting,
    onSaveCurrent: submitCurrentRequest,
    onCopyFromCurrent: () => runRebalancingAction(async () => {
      const response = await copyCurrentToRebalancingDraft(rebalancingForm.client_id);
      const draft = draftFromResponse(response);
      if (!draft) throw new Error(envelopeMessage(response));
      setPlannedForm(draft);
    }),
    onSaveDraft: () => runRebalancingAction(async () => {
      if (!plannedForm) return;
      setPlannedForm(draftFromResponse(await saveRebalancingDraft({ ...plannedForm, client_id: rebalancingForm.client_id })));
      setChangedDraftFields(new Set());
    }),
    onDiscardDraft: () => runRebalancingAction(async () => {
      await discardRebalancingDraft(rebalancingForm.client_id);
      setPlannedForm(null);
      setHasRebalancingChatTurn(false);
    }),
    onMarkExecuted: () => {
      if (!plannedForm || !window.confirm('Apply this draft to the investment? It will replace the Current Investment and the draft will be cleared.')) return;
      void runRebalancingAction(async () => {
        const response = await markRebalancingDraftExecuted(rebalancingForm.client_id);
        applyAcceptedCurrent(response, plannedForm);
        setResult(response);
        setIsDrawerOpen(true);
      });
    },
  };

  function shouldOpenDrawerForResponse(response: unknown): boolean {
    return Boolean(
      asEarningsResponse(response)?.cards?.length
      || asLivePriceResponse(response)?.result
      || asRatioRetrieverResponse(response)?.data
      || asNewsSentimentResponse(response)?.result
      || asRebalancingBaselineResponse(response)?.data
      || asRebalancingChatResponse(response)?.data
      || asRebalancingRememberResponse(response),
    );
  }

  async function submitCurrentRequest() {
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
              : entrypoint === 'rebalancing'
                ? rebalancingBaseline
                  ? await chatRebalancingAssistant({ client_id: rebalancingForm.client_id, query: query.trim(), history: rebalancingChat.slice(-20) })
                  : await acceptRebalancingBaseline(rebalancingForm)
                : await summariseEarningsCall(payload);
      if (entrypoint === 'rebalancing') applyAcceptedCurrent(response, rebalancingForm);
      const chatReply = entrypoint === 'rebalancing' || entrypoint === 'assistant' ? asRebalancingChatResponse(response) : null;
      if (entrypoint === 'rebalancing' && chatReply) {
        const userTurn: RebalancingChatTurn = { role: 'user', content: query.trim() };
        setRebalancingChat((turns) => [...turns, userTurn, { role: 'assistant', content: chatReply.message }]);
        setLastRebalancingChanges(chatReply.data?.applied_changes ?? []);
      }
      if (chatReply?.status === 'success') {
        setHasRebalancingChatTurn(true);
        const updated = draftFromResponse(chatReply);
        if (entrypoint === 'rebalancing' && chatReply.data?.applied_changes?.length && updated) {
          setChangedDraftFields(plannedForm ? diffDraftFields(plannedForm, updated) : new Set());
          setPlannedForm(updated);
        }
      }
      setResult(response);
      setIsDrawerOpen(entrypoint !== 'assistant' || shouldOpenDrawerForResponse(response));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setIsDrawerOpen(true);
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await submitCurrentRequest();
  }

  async function rememberCurrentRebalancingAnalysis() {
    setIsSubmitting(true);
    setError(null);
    try {
      const lastUser = [...rebalancingChat].reverse().find((turn) => turn.role === 'user');
      const lastReply = rebalancingChat[rebalancingChat.length - 1];
      if (!lastUser || lastReply?.role !== 'assistant') return;
      const response = await rememberRebalancingAnalysis({
        client_id: rebalancingForm.client_id,
        user_message: lastUser.content,
        assistant_reply: lastReply.content,
        applied_changes: lastRebalancingChanges,
      });
      setResult(response);
      setIsDrawerOpen(true);
      setIsDrawerExpanded(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setIsDrawerOpen(true);
    } finally {
      setIsSubmitting(false);
    }
  }

  async function clearCurrentRebalancingMemory() {
    if (!window.confirm('Clear all remembered decisions for this client? Drafts and the Current Investment are not affected.')) return;
    await runRebalancingAction(async () => {
      setResult(await clearRebalancingMemory(rebalancingForm.client_id));
      setIsDrawerOpen(true);
    });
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
            <button className={entrypoint === 'assistant' ? 'active' : ''} onClick={() => selectEntrypoint('assistant')}>Auto</button>
            <button className={entrypoint !== 'assistant' ? 'active' : ''} onClick={() => selectEntrypoint('earnings')}>Direct</button>
          </div>
          <p>Auto lets the orchestrator pick tools. Direct talks to a selected specialist agent.</p>
        </div>

        <div className="side-block">
          <div className="side-label">AGENTS</div>
          <button className={`agent-item ${entrypoint === 'earnings' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => selectEntrypoint('earnings')}><span>📄</span><b>Earnings</b><em>{error && entrypoint === 'earnings' ? 'Error' : 'Live'}</em></button>
          <button className={`agent-item ${entrypoint === 'live_price' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => selectEntrypoint('live_price')}><span>📈</span><b>Live price</b><em>{error && entrypoint === 'live_price' ? 'Error' : 'Live'}</em></button>
          <button className={`agent-item ${entrypoint === 'ratio_retriever' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => selectEntrypoint('ratio_retriever')}><span>%</span><b>Ratios</b><em>{error && entrypoint === 'ratio_retriever' ? 'Error' : 'Live'}</em></button>
          <button className={`agent-item ${entrypoint === 'news_sentiment' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => selectEntrypoint('news_sentiment')}><span>📰</span><b>News</b><em>{error && entrypoint === 'news_sentiment' ? 'Error' : 'Live'}</em></button>
          <button className={`agent-item ${entrypoint === 'rebalancing' ? 'active' : ''} ${error ? 'agent-error' : ''}`} onClick={() => selectEntrypoint('rebalancing')}><span>⚖</span><b>Rebalance</b><em>{rebalancingBaseline ? 'Ready' : 'Setup'}</em></button>
        </div>

        <div className="health-card">
          <div className="side-label">SYSTEM</div>
          <div className="status-dot-row"><span className={`dot ${healthStatus === 'ok' ? 'green' : 'amber'}`} />API {healthStatus}</div>
          <div className="muted">Gemini + Alpha Vantage</div>
        </div>
      </aside>

      <section className={`chat-pane ${hasDrawerContent && isDrawerOpen && !isDrawerExpanded ? 'drawer-open' : ''}`}>
        <header className="topbar">
          <h1>{entrypoint === 'rebalancing' ? 'Rebalancing assistant' : 'New conversation'}</h1>
          <span className="model-pill">Gemini Flash Lite</span>
        </header>

        {entrypoint === 'rebalancing' && <SourceOfTruthPanel response={rebalancingBaseline} hasPlannedInvestment={Boolean(plannedForm)} />}

        <div className="conversation">
          {entrypoint === 'rebalancing' && rebalancingChat.length > 0
            ? rebalancingChat.slice(0, -2).map((turn, index) => (
                turn.role === 'user'
                  ? <div className="user-bubble" key={index}>{turn.content}</div>
                  : <div className="assistant-message chat-text-message" key={index}><div className="message-label green"><span />Rebalancing Assistant</div><p>{turn.content}</p></div>
              ))
            : null}
          <div className="user-bubble">{entrypoint === 'rebalancing' && rebalancingChat.length >= 2 ? rebalancingChat[rebalancingChat.length - 2].content : query || 'Ask anything about an earnings call.'}</div>

          {assistantMessage && (
            <div className="assistant-message chat-text-message">
              <div className="message-label blue"><span />Orchestrator</div>
              <p>{assistantMessage}</p>
            </div>
          )}

          {showFollowUp && (
            <div className="assistant-message chat-text-message">
              <div className="message-label blue"><span />Clarification</div>
              <p>{assistantFollowUp}</p>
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

          {ratioRetrieverResponse?.data && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label green"><span />Ratio Retriever</div>
              <p>{ratioRetrieverResponse.message ?? 'Latest annual ratios are ready in the result slider.'}</p>
              <div className="chips">
                <span>{entrypoint === 'assistant' ? 'Auto-routed' : 'Direct'}</span>
                <span>{ratioRetrieverResponse.status ?? 'success'}</span>
                <span>{ratioRetrieverResponse.data.ticker}</span>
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

          {rebalancingResponse?.data && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className="message-label green"><span />Rebalancing Assistant</div>
              <p>{rebalancingResponse.message ?? 'Portfolio baseline accepted as the source of truth.'}</p>
              <div className="chips">
                <span>{rebalancingResponse.status}</span>
                <span>{dollarsFromCents(rebalancingResponse.data.baseline.total_portfolio_value_cents)}</span>
                <span>{rebalancingResponse.data.baseline.holdings?.length ?? 0} holdings</span>
                <span>weights: {percentFromBps(rebalancingResponse.data.baseline.weight_total_bps)}</span>
                <span>proposal: {rebalancingResponse.data.analysis.proposal_status?.replace(/_/g, ' ')}</span>
              </div>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {rebalancingChatResponse && (
            <div className={`assistant-message compact-result ${isChatResultExpanded ? 'expanded' : ''}`}>
              <div className={rebalancingChatResponse.status === 'success' ? 'message-label green' : 'message-label red'}><span />Rebalancing Assistant</div>
              <p>{rebalancingChatResponse.message ?? 'Working-session analysis is ready.'}</p>
              {Boolean(rebalancingChatResponse.data?.applied_changes?.length) && (
                <ul className="warning-list">{rebalancingChatResponse.data?.applied_changes?.map((item) => <li key={item}>{item}</li>)}</ul>
              )}
              <div className="chips">
                <span>{rebalancingChatResponse.status}</span>
                {Boolean(rebalancingChatResponse.data?.remembered_guidance?.length) && <span>remembered guidance</span>}
                {rebalancingChatResponse.data && <span>breaches: {rebalancingChatResponse.data.analysis.breach_count ?? 0}</span>}
                {rebalancingChatResponse.data && <span>proposal: {rebalancingChatResponse.data.analysis.proposal_status?.replace(/_/g, ' ')}</span>}
              </div>
              <button type="button" className="expand-link" onClick={() => setIsChatResultExpanded((value) => !value)}>
                {isChatResultExpanded ? 'Minimize' : 'Expand'}
              </button>
            </div>
          )}

          {rebalancingRememberResponse && (
            <div className="assistant-message compact-result expanded">
              <div className={rebalancingRememberResponse.status === 'success' ? 'message-label green' : 'message-label red'}><span />Episodic Memory</div>
              <p>{rebalancingRememberResponse.message ?? 'Memory request completed.'}</p>
              <div className="chips"><span>{rebalancingRememberResponse.status}</span><span>client scoped</span><span>guidance only</span></div>
            </div>
          )}

          {!result && !error && (
            <div className="assistant-message">
              <div className="message-label blue"><span />Orchestrator</div>
              <p>{entrypoint === 'rebalancing' && !rebalancingBaseline ? 'Save Current Investment in the right-hand panel, then copy it into Planned Investment. Chat analyzes the Planned Investment.' : 'Ask for an earnings-call summary, latest stock price, or latest annual ratios and I will route it to the right tool.'}</p>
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
          {entrypoint === 'rebalancing' && (
            <div className="memory-actions">
              <button
                type="button"
                className="secondary-action"
                onClick={rememberCurrentRebalancingAnalysis}
                disabled={isSubmitting || !plannedForm || rebalancingChat[rebalancingChat.length - 1]?.role !== 'assistant'}
              >
                Remember my decision
              </button>
              <button type="button" className="secondary-action" onClick={clearCurrentRebalancingMemory} disabled={isSubmitting}>
                Clear memory
              </button>
            </div>
          )}
          <div className="composer">
            <input
              aria-label="Message the orchestrator"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              disabled={entrypoint === 'rebalancing' && !rebalancingBaseline}
              placeholder={entrypoint === 'rebalancing' && !rebalancingBaseline ? 'Save Current Investment first' : 'Ask anything, for example: latest price for Apple or earnings summary for Microsoft'}
            />
            <button type="submit" disabled={isSubmitting || (entrypoint === 'rebalancing' && !rebalancingBaseline)} aria-label="Send message">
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
          rebalancingResponse={rebalancingResponse}
          rebalancingChatResponse={rebalancingChatResponse}
          rebalancing={rebalancingWorkspace}
          entrypoint={entrypoint}
          hasDirectForm={hasDirectForm}
          companyName={companyName}
          ticker={ticker}
          newsCount={newsCount}
          periodType={periodType}
          fiscalYear={fiscalYear}
          fiscalQuarter={fiscalQuarter}
          setCompanyName={setCompanyName}
          setTicker={setTicker}
          setNewsCount={setNewsCount}
          setPeriodType={setPeriodType}
          setFiscalYear={setFiscalYear}
          setFiscalQuarter={setFiscalQuarter}
          onRun={submitCurrentRequest}
          isSubmitting={isSubmitting}
          onRemember={rememberCurrentRebalancingAnalysis}
          canRememberRebalancing={entrypoint === 'rebalancing' && Boolean(plannedForm) && hasRebalancingChatTurn && rebalancingChat.length >= 2}
          rebalancingRememberResponse={rebalancingRememberResponse}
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
  rebalancingResponse,
  rebalancingChatResponse,
  rebalancing,
  entrypoint,
  hasDirectForm,
  companyName,
  ticker,
  newsCount,
  periodType,
  fiscalYear,
  fiscalQuarter,
  setCompanyName,
  setTicker,
  setNewsCount,
  setPeriodType,
  setFiscalYear,
  setFiscalQuarter,
  onRun,
  isSubmitting,
  onRemember,
  canRememberRebalancing,
  rebalancingRememberResponse,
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
  rebalancingResponse: RebalancingBaselineResponse | null;
  rebalancingChatResponse: RebalancingChatResponse | null;
  rebalancing: RebalancingWorkspaceProps;
  entrypoint: Entrypoint;
  hasDirectForm: boolean;
  companyName: string;
  ticker: string;
  newsCount: string;
  periodType: PeriodType;
  fiscalYear: string;
  fiscalQuarter: FiscalQuarter;
  setCompanyName: (value: string) => void;
  setTicker: (value: string) => void;
  setNewsCount: (value: string) => void;
  setPeriodType: (value: PeriodType) => void;
  setFiscalYear: (value: string) => void;
  setFiscalQuarter: (value: FiscalQuarter) => void;
  onRun: () => void;
  isSubmitting: boolean;
  onRemember: () => void;
  canRememberRebalancing: boolean;
  rebalancingRememberResponse: RebalancingRememberResponse | null;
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
        ) : hasDirectForm ? (
          <DirectAgentForm
            entrypoint={entrypoint}
            companyName={companyName}
            ticker={ticker}
            newsCount={newsCount}
            periodType={periodType}
            fiscalYear={fiscalYear}
            fiscalQuarter={fiscalQuarter}
            setCompanyName={setCompanyName}
            setTicker={setTicker}
            setNewsCount={setNewsCount}
            setPeriodType={setPeriodType}
            setFiscalYear={setFiscalYear}
            setFiscalQuarter={setFiscalQuarter}
            rebalancing={rebalancing}
            onRun={onRun}
            onCancel={onClose}
            isSubmitting={isSubmitting}
          />
        ) : (
          <SuccessDetails
            result={result}
            card={card}
            earningsResponse={earningsResponse}
            livePriceResponse={livePriceResponse}
            ratioRetrieverResponse={ratioRetrieverResponse}
            newsSentimentResponse={newsSentimentResponse}
            rebalancingResponse={rebalancingResponse}
            rebalancingChatResponse={rebalancingChatResponse}
            rebalancingRememberResponse={rebalancingRememberResponse}
            onRemember={onRemember}
            canRememberRebalancing={canRememberRebalancing}
            isSubmitting={isSubmitting}
            onCopy={onCopy}
          />
        )}
      </div>
    </aside>
  );
}

function DirectAgentForm({
  entrypoint,
  companyName,
  ticker,
  newsCount,
  periodType,
  fiscalYear,
  fiscalQuarter,
  rebalancing,
  setCompanyName,
  setTicker,
  setNewsCount,
  setPeriodType,
  setFiscalYear,
  setFiscalQuarter,
  onRun,
  onCancel,
  isSubmitting,
}: {
  entrypoint: Entrypoint;
  companyName: string;
  ticker: string;
  newsCount: string;
  periodType: PeriodType;
  fiscalYear: string;
  fiscalQuarter: FiscalQuarter;
  rebalancing: RebalancingWorkspaceProps;
  setCompanyName: (value: string) => void;
  setTicker: (value: string) => void;
  setNewsCount: (value: string) => void;
  setPeriodType: (value: PeriodType) => void;
  setFiscalYear: (value: string) => void;
  setFiscalQuarter: (value: FiscalQuarter) => void;
  onRun: () => void;
  onCancel: () => void;
  isSubmitting: boolean;
}) {
  const agentTitle = entrypoint === 'live_price'
    ? 'Live Price'
    : entrypoint === 'ratio_retriever'
      ? 'Ratio Retriever'
      : entrypoint === 'news_sentiment'
        ? 'News Sentiment'
        : entrypoint === 'rebalancing'
          ? 'Rebalancing Baseline'
          : 'Earnings Summariser';
  const agentSubtitle = entrypoint === 'live_price'
    ? 'Latest stock price'
    : entrypoint === 'ratio_retriever'
      ? 'Latest annual ratios'
      : entrypoint === 'news_sentiment'
        ? 'Hybrid news and market impact'
        : entrypoint === 'rebalancing'
          ? 'Required source-of-truth portfolio form'
          : 'Earnings call summary';
  const canRun = entrypoint === 'live_price' || entrypoint === 'ratio_retriever'
    ? Boolean(ticker.trim())
    : entrypoint === 'news_sentiment'
      ? Boolean(companyName.trim())
      : Boolean(companyName.trim() || ticker.trim());

  if (entrypoint === 'rebalancing') {
    return <RebalancingWorkspace {...rebalancing} onCancel={onCancel} />;
  }

  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>{agentTitle}</h2>
            <span className="ticker-pill">INPUT</span>
          </div>
          <div className="muted">{agentSubtitle}</div>
        </div>
        <span className="status-pill neutral">Needs details</span>
      </div>

      <div className="single-view">
        <section className="detail-block agent-form-block">
          {(entrypoint === 'earnings' || entrypoint === 'news_sentiment') && (
            <label>
              <span>Company</span>
              <input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Apple Inc." />
            </label>
          )}
          {(entrypoint === 'earnings' || entrypoint === 'live_price' || entrypoint === 'ratio_retriever') && (
            <label>
              <span>Ticker</span>
              <input value={ticker} onChange={(event) => setTicker(event.target.value.toUpperCase())} placeholder={entrypoint === 'earnings' ? 'AAPL optional' : 'AAPL required'} />
            </label>
          )}
          {entrypoint === 'earnings' && (
            <>
              <label className="wide-field">
                <span>Period</span>
                <select value={periodType} onChange={(event) => setPeriodType(event.target.value as PeriodType)}>
                  {periodTypes.map((type) => <option key={type} value={type}>{type.replace(/_/g, ' ')}</option>)}
                </select>
              </label>
              <label>
                <span>Fiscal quarter</span>
                <select value={fiscalQuarter} onChange={(event) => setFiscalQuarter(event.target.value as FiscalQuarter)} disabled={periodType !== 'specific_quarter'}>
                  {fiscalQuarters.map((quarter) => <option key={quarter} value={quarter}>{quarter}</option>)}
                </select>
              </label>
              <label>
                <span>Fiscal year</span>
                <input value={fiscalYear} onChange={(event) => setFiscalYear(event.target.value)} placeholder="2025" inputMode="numeric" />
              </label>
            </>
          )}
          {entrypoint === 'news_sentiment' && (
            <label>
              <span>News count</span>
              <input value={newsCount} onChange={(event) => setNewsCount(event.target.value)} type="number" min="1" max="10" placeholder="5" />
            </label>
          )}
          {(entrypoint === 'live_price' || entrypoint === 'ratio_retriever') && (
            <label>
              <span>Company name optional</span>
              <input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Apple Inc." />
            </label>
          )}
        </section>

        <section className="detail-block">
          <div className="section-label">YOU WILL GET</div>
          <div className="chips form-chip-row">
            {(entrypoint === 'earnings' ? ['Revenue', 'Net income', 'Diluted EPS', 'Gross margin', 'Outlook', 'Risks']
              : entrypoint === 'live_price' ? ['Latest price', 'Currency', 'Exchange', 'Market state']
              : entrypoint === 'ratio_retriever' ? ['Profitability', 'Valuation', 'Liquidity', 'Annual period']
              : entrypoint === 'news_sentiment' ? ['Accepted news', 'Quality scores', 'Provider trace', 'Market impact']
              : ['Validated baseline', 'Source-of-truth top panel', 'Deterministic warnings']).map((item) => <span key={item}>{item}</span>)}
          </div>
        </section>
      </div>

      <footer className="summary-actions">
        <button type="button" onClick={onRun} disabled={isSubmitting || !canRun}>{isSubmitting ? 'Running…' : 'Run agent'}</button>
        <button type="button" className="secondary-action" onClick={onCancel}>Cancel</button>
        <span>Prefilled from your message when available. Edit anything before running.</span>
      </footer>
    </>
  );
}

interface RebalancingWorkspaceProps {
  currentForm: RebalancingBaselinePayload;
  setCurrentForm: Dispatch<SetStateAction<RebalancingBaselinePayload>>;
  plannedForm: RebalancingBaselinePayload | null;
  setPlannedForm: Dispatch<SetStateAction<RebalancingBaselinePayload | null>>;
  changedDraftFields: Set<string>;
  hasCurrent: boolean;
  isSubmitting: boolean;
  onSaveCurrent: () => void;
  onCopyFromCurrent: () => void;
  onSaveDraft: () => void;
  onDiscardDraft: () => void;
  onMarkExecuted: () => void;
}

// Right-hand panel: Current Investment (source of truth) and Planned Investment (draft) for one client.
function RebalancingWorkspace({
  currentForm,
  setCurrentForm,
  plannedForm,
  setPlannedForm,
  changedDraftFields,
  hasCurrent,
  isSubmitting,
  onSaveCurrent,
  onCopyFromCurrent,
  onSaveDraft,
  onDiscardDraft,
  onMarkExecuted,
  onCancel,
}: RebalancingWorkspaceProps & { onCancel: () => void }) {
  const setPlanned: Dispatch<SetStateAction<RebalancingBaselinePayload>> = (value) =>
    setPlannedForm((current) => (current ? (typeof value === 'function' ? value(current) : value) : current));

  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>Rebalancing portfolio</h2>
          </div>
          <div className="muted">Investment is the saved source of truth. Draft is the working copy that chat analyzes and edits; changed fields are highlighted.</div>
        </div>
        <label>
          <span className="muted">Client </span>
          <select value={currentForm.client_id} onChange={(event) => setCurrentForm((current) => ({ ...current, client_id: event.target.value as RebalancingClientId }))}>
            {rebalancingClients.map((client) => <option key={client.id} value={client.id}>{client.label}</option>)}
          </select>
        </label>
      </div>

      <div className="workspace-columns">
        <div className="workspace-column">
          <div className="section-label">INVESTMENT FORM</div>
          <PortfolioFormFields form={currentForm} setForm={setCurrentForm} />
          <footer className="summary-actions">
            <button type="button" onClick={onSaveCurrent} disabled={isSubmitting || !canRunRebalancingForm(currentForm)}>{isSubmitting ? 'Saving…' : 'Save investment'}</button>
            <button type="button" className="secondary-action" onClick={onCancel}>Cancel</button>
            <span>Saving the investment clears any draft.</span>
          </footer>
        </div>

        <div className="workspace-column">
          <div className="section-label">DRAFT FORM</div>
          {plannedForm ? (
            <>
              <PortfolioFormFields form={plannedForm} setForm={setPlanned} changed={changedDraftFields} />
              <footer className="summary-actions">
                <button type="button" onClick={onSaveDraft} disabled={isSubmitting || !canRunRebalancingForm(plannedForm)}>Save draft</button>
                <button type="button" className="secondary-action" onClick={onDiscardDraft} disabled={isSubmitting}>Discard</button>
                <button type="button" className="secondary-action" onClick={onMarkExecuted} disabled={isSubmitting}>Apply draft to investment</button>
              </footer>
            </>
          ) : (
            <div className="single-view">
              <section className="detail-block">
                <p className="empty-state-copy">No draft yet. Copy the investment to start planning.</p>
                <button type="button" onClick={onCopyFromCurrent} disabled={isSubmitting || !hasCurrent}>Copy from investment</button>
                {!hasCurrent && <p className="empty-state-copy">Save the investment first.</p>}
              </section>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

// Field keys used for chat-edit highlighting: scalar names, `holding:<company>:<field>`, `target:<sector>`.
function diffDraftFields(before: RebalancingBaselinePayload, after: RebalancingBaselinePayload): Set<string> {
  const changed = new Set<string>();
  const scalars = ['total_portfolio_value', 'cash_amount', 'max_sector_weight_percent', 'min_defensive_sector_weight_percent', 'max_single_ticker_weight_percent', 'liquidity_bucket_amount'] as const;
  const same = (a?: string, b?: string) => (a === undefined || a === '' ? b === undefined || b === '' : b !== undefined && b !== '' && Number(a) === Number(b));
  scalars.forEach((key) => { if (!same(before[key], after[key])) changed.add(key); });
  after.holdings.forEach((row) => {
    const old = before.holdings.find((item) => item.company_name.toLowerCase() === row.company_name.toLowerCase());
    (['shares', 'price', 'market_value', 'sector'] as const).forEach((field) => {
      const differs = field === 'sector' ? old?.sector !== row.sector : !old || !same(old[field], row[field]);
      if (differs) changed.add(`holding:${row.company_name.toLowerCase()}:${field}`);
    });
  });
  after.target_sector_weights.forEach((row) => {
    const old = before.target_sector_weights.find((item) => item.sector.toLowerCase() === row.sector.toLowerCase());
    if (!old || !same(old.weight_percent, row.weight_percent)) changed.add(`target:${row.sector.toLowerCase()}`);
  });
  return changed;
}

// Every portfolio field, shared by the Current and Planned Investment tabs.
function PortfolioFormFields({ form, setForm, changed }: { form: RebalancingBaselinePayload; setForm: Dispatch<SetStateAction<RebalancingBaselinePayload>>; changed?: Set<string> }) {
  const mark = (key: string) => (changed?.has(key) ? 'field-changed' : undefined);
  const updateHolding = (index: number, field: keyof RebalancingBaselinePayload['holdings'][number], value: string) =>
    setForm((current) => ({ ...current, holdings: current.holdings.map((row, i) => (i === index ? { ...row, [field]: value } : row)) }));
  const addHolding = () =>
    setForm((current) => ({ ...current, holdings: [...current.holdings, { company_name: '', shares: '', price: '', market_value: '', sector: '' }] }));
  const removeHolding = (index: number) =>
    setForm((current) => ({ ...current, holdings: current.holdings.filter((_, i) => i !== index) }));
  const updateSectorTarget = (index: number, field: keyof RebalancingBaselinePayload['target_sector_weights'][number], value: string) =>
    setForm((current) => ({ ...current, target_sector_weights: current.target_sector_weights.map((row, i) => (i === index ? { ...row, [field]: value } : row)) }));
  const addSectorTarget = () =>
    setForm((current) => ({ ...current, target_sector_weights: [...current.target_sector_weights, { sector: '', weight_percent: '' }] }));
  const removeSectorTarget = (index: number) =>
    setForm((current) => ({ ...current, target_sector_weights: current.target_sector_weights.filter((_, i) => i !== index) }));

  return (
      <div className="single-view">
        <section className="detail-block agent-form-block">
          <label>
            <span>Portfolio name</span>
            <input value={form.portfolio_name} onChange={(event) => setForm((current) => ({ ...current, portfolio_name: event.target.value }))} />
          </label>
          <label>
            <span>Currency</span>
            <input value="USD" disabled />
          </label>
          <label>
            <span>Total portfolio value</span>
            <input className={mark('total_portfolio_value')} value={form.total_portfolio_value} onChange={(event) => setForm((current) => ({ ...current, total_portfolio_value: event.target.value }))} inputMode="decimal" placeholder="100000.00" />
          </label>
          <label>
            <span>Cash amount</span>
            <input className={mark('cash_amount')} value={form.cash_amount} onChange={(event) => setForm((current) => ({ ...current, cash_amount: event.target.value }))} inputMode="decimal" placeholder="5000.00" />
          </label>
          <label>
            <span>Wishlist tickers</span>
            <input value={form.wishlist_tickers.join(', ')} onChange={(event) => setForm((current) => ({ ...current, wishlist_tickers: splitCsv(event.target.value) }))} placeholder="VTI, SCHD" />
          </label>
          <label>
            <span>Macro flags</span>
            <input value={form.macro_flags.join(', ')} onChange={(event) => setForm((current) => ({ ...current, macro_flags: splitCsv(event.target.value) }))} placeholder="higher rates, risk-off" />
          </label>
          <label className="wide-field">
            <span>Short-term liquidity need</span>
            <input value={form.short_term_liquidity_need ?? ''} onChange={(event) => setForm((current) => ({ ...current, short_term_liquidity_need: event.target.value || undefined }))} placeholder="Client needs $5,000 available within 90 days." />
          </label>
        </section>

        <section className="detail-block">
          <div className="section-label">PRECISE HOLDINGS</div>
          <div className="holding-grid holding-grid-head"><span>Company</span><span>Shares</span><span>Price</span><span>Market value</span><span>Sector</span><span /></div>
          {form.holdings.map((holding, index) => (
            <div className="holding-grid" key={`${holding.company_name}-${index}`}>
              <label className="inline-resolved-field">
                <input value={holding.company_name} onChange={(event) => updateHolding(index, 'company_name', event.target.value)} placeholder="Apple" />
                {holding.resolved_ticker && <em>Resolved ticker: {holding.resolved_company_name ? `${holding.resolved_company_name} / ` : ''}{holding.resolved_ticker}</em>}
              </label>
              <input className={mark(`holding:${holding.company_name.toLowerCase()}:shares`)} value={holding.shares} onChange={(event) => updateHolding(index, 'shares', event.target.value)} inputMode="decimal" placeholder="100" />
              <input className={mark(`holding:${holding.company_name.toLowerCase()}:price`)} value={holding.price} onChange={(event) => updateHolding(index, 'price', event.target.value)} inputMode="decimal" placeholder="150.00" />
              <input className={mark(`holding:${holding.company_name.toLowerCase()}:market_value`)} value={holding.market_value} onChange={(event) => updateHolding(index, 'market_value', event.target.value)} inputMode="decimal" placeholder="15000.00" />
              <input className={mark(`holding:${holding.company_name.toLowerCase()}:sector`)} value={holding.sector} onChange={(event) => updateHolding(index, 'sector', event.target.value)} placeholder="Technology" />
              <button type="button" className="mini-button" onClick={() => removeHolding(index)} disabled={form.holdings.length === 1}>Remove</button>
            </div>
          ))}
          <button type="button" className="secondary-action inline-action" onClick={addHolding}>Add holding</button>
        </section>

        <section className="detail-block">
          <div className="section-label">TARGET SECTOR WEIGHTS</div>
          <div className="target-grid target-grid-head"><span>Sector</span><span>Target %</span><span /></div>
          {form.target_sector_weights.map((target, index) => (
            <div className="target-grid" key={`${target.sector}-${index}`}>
              <input value={target.sector} onChange={(event) => updateSectorTarget(index, 'sector', event.target.value)} placeholder="Technology" />
              <input className={mark(`target:${target.sector.toLowerCase()}`)} value={target.weight_percent} onChange={(event) => updateSectorTarget(index, 'weight_percent', event.target.value)} inputMode="decimal" placeholder="55" />
              <button type="button" className="mini-button" onClick={() => removeSectorTarget(index)}>Remove</button>
            </div>
          ))}
          <button type="button" className="secondary-action inline-action" onClick={addSectorTarget}>Add sector target</button>
        </section>

        <section className="detail-block agent-form-block">
          <label>
            <span>Max sector weight %</span>
            <input className={mark('max_sector_weight_percent')} value={form.max_sector_weight_percent ?? ''} onChange={(event) => setForm((current) => ({ ...current, max_sector_weight_percent: event.target.value || undefined }))} />
          </label>
          <label>
            <span>Min defensive sector %</span>
            <input className={mark('min_defensive_sector_weight_percent')} value={form.min_defensive_sector_weight_percent ?? ''} onChange={(event) => setForm((current) => ({ ...current, min_defensive_sector_weight_percent: event.target.value || undefined }))} />
          </label>
          <label>
            <span>Max single ticker %</span>
            <input className={mark('max_single_ticker_weight_percent')} value={form.max_single_ticker_weight_percent ?? ''} onChange={(event) => setForm((current) => ({ ...current, max_single_ticker_weight_percent: event.target.value || undefined }))} />
          </label>
          <label>
            <span>Liquidity bucket amount</span>
            <input className={mark('liquidity_bucket_amount')} value={form.liquidity_bucket_amount ?? ''} onChange={(event) => setForm((current) => ({ ...current, liquidity_bucket_amount: event.target.value || undefined }))} />
          </label>
          <label className="wide-field">
            <span>Defensive sectors</span>
            <input value={form.defensive_sectors.join(', ')} onChange={(event) => setForm((current) => ({ ...current, defensive_sectors: splitCsv(event.target.value) }))} placeholder="Healthcare, Utilities, Consumer Staples" />
          </label>
        </section>
      </div>
  );
}

// Envelope helpers for the draft endpoints.
function envelopeMessage(response: unknown): string {
  return isRecord(response) && typeof response.message === 'string' ? response.message : 'Request failed.';
}

function draftFromResponse(response: unknown): RebalancingBaselinePayload | null {
  if (!isRecord(response) || !isRecord(response.data) || !isRecord(response.data.draft)) return null;
  return toFormValues(response.data.draft);
}

// Backend sends Decimals as strings or numbers; the form keeps everything as strings.
function toFormValues(draft: AnyRecord): RebalancingBaselinePayload {
  const text = (value: unknown) => (value === null || value === undefined ? '' : String(value));
  const optional = (value: unknown) => (value === null || value === undefined ? undefined : String(value));
  const rows = (value: unknown) => (Array.isArray(value) ? (value as AnyRecord[]) : []);
  return {
    client_id: draft.client_id as RebalancingClientId,
    portfolio_name: text(draft.portfolio_name),
    currency: 'USD',
    total_portfolio_value: text(draft.total_portfolio_value),
    cash_amount: text(draft.cash_amount),
    holdings: rows(draft.holdings).map((row) => ({
      company_name: text(row.company_name),
      shares: text(row.shares),
      price: text(row.price),
      market_value: text(row.market_value),
      sector: text(row.sector),
    })),
    target_sector_weights: rows(draft.target_sector_weights).map((row) => ({ sector: text(row.sector), weight_percent: text(row.weight_percent) })),
    wishlist_tickers: (draft.wishlist_tickers as string[] | undefined) ?? [],
    macro_flags: (draft.macro_flags as string[] | undefined) ?? [],
    short_term_liquidity_need: optional(draft.short_term_liquidity_need),
    max_sector_weight_percent: optional(draft.max_sector_weight_percent),
    min_defensive_sector_weight_percent: optional(draft.min_defensive_sector_weight_percent),
    max_single_ticker_weight_percent: optional(draft.max_single_ticker_weight_percent),
    liquidity_bucket_amount: optional(draft.liquidity_bucket_amount),
    defensive_sectors: (draft.defensive_sectors as string[] | undefined) ?? [],
  };
}

function withResolvedTickers(
  holdings: RebalancingBaselinePayload['holdings'],
  resolved: NormalizedHoldingView[] | undefined,
): RebalancingBaselinePayload['holdings'] {
  return holdings.map((holding, index) => {
    const row = resolved?.[index];
    return row ? { ...holding, resolved_company_name: row.resolved_company_name ?? undefined, resolved_ticker: row.ticker } : holding;
  });
}

function SourceOfTruthPanel({ response, hasPlannedInvestment }: { response: RebalancingBaselineResponse | null; hasPlannedInvestment: boolean }) {
  const baseline = response?.data?.baseline;
  const analysis = response?.data?.analysis;
  if (!baseline) {
    return (
      <section className="source-truth-panel empty-source">
        <div>
          <div className="section-label">SOURCE OF TRUTH</div>
          <h3>Current Investment required</h3>
          <p>Open the Rebalance slider, fill the Current Investment form, then click Save Current Investment.</p>
        </div>
        <span className="status-pill risk">Locked</span>
      </section>
    );
  }

  return (
    <section className="source-truth-panel">
      <div>
        <div className="section-label">CURRENT INVESTMENT · SOURCE OF TRUTH</div>
        <h3>{baseline.portfolio_name ?? 'Rebalancing portfolio'}</h3>
        <span className={`status-pill ${hasPlannedInvestment ? 'positive' : 'neutral'}`}>{hasPlannedInvestment ? 'Planned Investment draft open' : 'No Planned Investment'}</span>
        <p>{response?.message ?? 'Accepted baseline'} This is analytical decision support, not autonomous trade execution.</p>
        <div className="chips">
          <span>{baseline.currency ?? 'USD'}</span>
          <span>Total {dollarsFromCents(baseline.total_portfolio_value_cents)}</span>
          <span>Cash {dollarsFromCents(baseline.cash_cents)} / {percentFromBps(baseline.cash_weight_bps)}</span>
            <span>{baseline.holdings?.length ?? 0} holdings</span>
          <span>weights {percentFromBps(baseline.weight_total_bps)}</span>
          {analysis && <span>breaches {analysis.breach_count ?? 0}</span>}
          {analysis && <span>proposal {analysis.proposal_status?.replace(/_/g, ' ')}</span>}
        </div>
        <div className="source-holdings-row">
          {baseline.holdings?.map((holding) => (
            <span key={holding.ticker}>{holding.resolved_company_name ?? holding.company_name ?? 'Company'} / {holding.ticker}</span>
          ))}
        </div>
      </div>
    </section>
  );
}

function RebalancingDetails({ response, onCopy }: { response: RebalancingBaselineResponse; onCopy: () => void }) {
  const baseline = response.data?.baseline;
  const analysis = response.data?.analysis;
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>{baseline?.portfolio_name ?? 'Rebalancing baseline'}</h2>
            <span className="ticker-pill">SOURCE</span>
          </div>
          <div className="muted">Validated portfolio baseline with deterministic Slice 3 trade proposal generation.</div>
        </div>
        <span className={`status-pill ${toneClass(response.status)}`}>{response.status}</span>
      </div>
      <div className="single-view">
        <section className="detail-block hero-block">
          <div className="section-label">ACCEPTED BASELINE</div>
          <h3>{dollarsFromCents(baseline?.total_portfolio_value_cents)} {baseline?.currency ?? 'USD'}</h3>
          <div className="pill-row">
            <span className="status-pill neutral">Cash: {dollarsFromCents(baseline?.cash_cents)}</span>
            <span className="status-pill neutral">Holdings: {baseline?.holdings?.length ?? 0}</span>
            <span className="status-pill neutral">Weight total: {percentFromBps(baseline?.weight_total_bps)}</span>
            <span className={`status-pill ${analysis?.analysis_status === 'breaches_found' ? 'risk' : 'positive'}`}>Breaches: {analysis?.breach_count ?? 0}</span>
          </div>
        </section>
        {analysis && <RebalancingAnalysisDetails analysis={analysis} />}
        {analysis && <RebalanceProposalDetails proposal={analysis} />}
        <section className="detail-block">
          <div className="section-label">HOLDINGS</div>
          <div className="baseline-table">
            {baseline?.holdings?.map((holding) => (
              <div key={holding.ticker}>
                <b>{holding.resolved_company_name ?? holding.company_name ?? 'Company'} / {holding.ticker}</b>
                <span>{holding.sector}</span>
                <span>{dollarsFromCents(holding.market_value_cents)}</span>
                <span>{percentFromBps(holding.current_weight_bps)}</span>
              </div>
            ))}
          </div>
        </section>
        <section className="detail-block">
          <div className="section-label">ASSUMPTIONS</div>
          <ul className="warning-list">{response.data?.assumptions?.map((item) => <li key={item}>{item}</li>)}</ul>
        </section>
        {Boolean(response.warnings?.length) && (
          <section className="detail-block">
            <div className="section-label">WARNINGS</div>
            <ul className="warning-list">{response.warnings?.map((item) => <li key={item}>{item}</li>)}</ul>
          </section>
        )}
      </div>
      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <span>Slice 3 generates deterministic trade proposals from accepted baseline data. This is not autonomous trade execution.</span>
      </footer>
    </>
  );
}

function RebalancingAnalysisDetails({ analysis }: { analysis: RebalancingAnalysisView }) {
  return (
    <>
      <section className="detail-block">
        <div className="section-label">DETERMINISTIC DIAGNOSIS</div>
        <div className="pill-row">
          <span className={`status-pill ${analysis.analysis_status === 'breaches_found' ? 'risk' : 'positive'}`}>Status: {analysis.analysis_status?.replace(/_/g, ' ') ?? 'unknown'}</span>
          <span className="status-pill neutral">Current total: {percentFromBps(analysis.current_allocation_weight_total_bps)}</span>
          <span className="status-pill neutral">Target total: {percentFromBps(analysis.target_allocation_weight_total_bps)}</span>
          <span className="status-pill neutral">Delta total: {signedPercentFromBps(analysis.delta_weight_total_bps)}</span>
        </div>
      </section>

      <section className="detail-block">
        <div className="section-label">CURRENT VS TARGET DELTAS</div>
        <div className="analysis-table">
          <div className="analysis-row analysis-head"><span>Allocation</span><span>Current</span><span>Target</span><span>Delta</span><span>$ delta</span></div>
          {analysis.deltas?.map((delta) => (
            <div className="analysis-row" key={delta.allocation_name}>
              <b>{delta.allocation_name ?? 'Allocation'}</b>
              <span>{percentFromBps(delta.current_weight_bps)}</span>
              <span>{percentFromBps(delta.target_weight_bps)}</span>
              <span className={(delta.delta_to_target_bps ?? 0) < 0 ? 'risk-text' : (delta.delta_to_target_bps ?? 0) > 0 ? 'positive-text' : ''}>{signedPercentFromBps(delta.delta_to_target_bps)}</span>
              <span>{signedDollarsFromCents(delta.delta_value_cents)}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="detail-block">
        <div className="section-label">POLICY BREACHES</div>
        {analysis.policy_breaches?.length ? (
          <div className="breach-list">
            {analysis.policy_breaches.map((breach, index) => (
              <div className="breach-card" key={`${breach.code}-${breach.subject}-${index}`}>
                <b>{breach.subject}</b>
                <p>{breach.message ?? breach.code}</p>
                <div className="chips">
                  <span>{breach.code?.replace(/_/g, ' ') ?? 'breach'}</span>
                  {breach.current_weight_bps !== null && breach.current_weight_bps !== undefined && <span>Current {percentFromBps(breach.current_weight_bps)}</span>}
                  {breach.limit_weight_bps !== null && breach.limit_weight_bps !== undefined && <span>Limit {percentFromBps(breach.limit_weight_bps)}</span>}
                  {breach.breach_weight_bps !== null && breach.breach_weight_bps !== undefined && <span>Over/under {percentFromBps(breach.breach_weight_bps)}</span>}
                  {breach.breach_value_cents !== null && breach.breach_value_cents !== undefined && <span>Shortfall {dollarsFromCents(breach.breach_value_cents)}</span>}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="empty-state-copy">No hard-constraint breaches were detected against the accepted baseline.</p>
        )}
      </section>
    </>
  );
}

function RebalanceProposalDetails({ proposal }: { proposal: RebalancingAnalysisView }) {
  return (
    <section className="detail-block">
      <div className="section-label">REBALANCE PROPOSAL</div>
      <div className="pill-row">
        <span className={`status-pill ${proposal.proposal_status === 'ready' ? 'positive' : proposal.proposal_status === 'blocked' ? 'risk' : 'neutral'}`}>Status: {proposal.proposal_status?.replace(/_/g, ' ') ?? 'unknown'}</span>
        <span className="status-pill neutral">Residual: {dollarsFromCents(proposal.residual_cash_cents)}</span>
      </div>
      <p className="empty-state-copy">{proposal.proposal_objective ?? 'Policy-breach repair plus drift correction.'}</p>

      {Boolean(proposal.blocked_reasons?.length) && (
        <div className="breach-list proposal-blocked-list">
          {proposal.blocked_reasons?.map((reason) => (
            <div className="breach-card" key={reason}>
              <b>Blocked by hard constraint</b>
              <p>{reason}</p>
            </div>
          ))}
        </div>
      )}

      {Boolean(proposal.trade_steps?.length) && (
        <div className="trade-step-list">
          {proposal.trade_steps?.map((step, index) => (
            <div className="trade-step-card" key={`${step.action}-${step.ticker ?? step.allocation_name}-${index}`}>
              <div>
                <b>{step.action?.toUpperCase()} {step.ticker ? `${step.company_name ?? 'Holding'} / ${step.ticker}` : step.allocation_name}</b>
                <p>{step.rationale}</p>
              </div>
              <div className="chips">
                <span>{step.allocation_name}</span>
                <span>Target {dollarsFromCents(step.target_trade_value_cents)}</span>
                {step.estimated_shares !== null && step.estimated_shares !== undefined && <span>{step.estimated_shares} shares @ {dollarsFromCents(step.price_cents)}</span>}
                {step.whole_share_value_cents !== null && step.whole_share_value_cents !== undefined && <span>Whole-share value {dollarsFromCents(step.whole_share_value_cents)}</span>}
                {Boolean(step.residual_cash_cents) && <span>Residual {dollarsFromCents(step.residual_cash_cents)}</span>}
              </div>
            </div>
          ))}
        </div>
      )}

      {Boolean(proposal.proposal_assumptions?.length) && (
        <ul className="warning-list proposal-assumptions">{proposal.proposal_assumptions?.map((item) => <li key={item}>{item}</li>)}</ul>
      )}
    </section>
  );
}

function RebalancingChatDetails({
  response,
  onRemember,
  canRemember,
  isSubmitting,
  onCopy,
}: {
  response: RebalancingChatResponse;
  onRemember: () => void;
  canRemember: boolean;
  isSubmitting: boolean;
  onCopy: () => void;
}) {
  const analysis = response.data?.analysis;
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>Planned Investment analysis</h2>
            <span className="ticker-pill">PLAN</span>
          </div>
          <div className="muted">Latest deterministic analysis of the Planned Investment draft (recomputed only when the draft changes).</div>
        </div>
        <span className={`status-pill ${response.status === 'success' ? 'positive' : 'risk'}`}>{response.status ?? 'success'}</span>
      </div>
      <div className="single-view">
        <section className="detail-block hero-block">
          <div className="section-label">CHAT RESPONSE</div>
          <p>{response.message ?? 'Planned Investment analysis is ready.'}</p>
          <div className="pill-row">
            <span className="status-pill neutral">Source: Planned Investment</span>
            <span className={`status-pill ${analysis?.analysis_status === 'breaches_found' ? 'risk' : 'positive'}`}>Breaches: {analysis?.breach_count ?? 0}</span>
          </div>
        </section>
        {Boolean(response.data?.remembered_guidance?.length) && (
          <section className="detail-block memory-guidance-block">
            <div className="section-label">REMEMBERED GUIDANCE</div>
            <p className="empty-state-copy">Remembered guidance is semantic context only. Source-of-truth facts and deterministic math still override it.</p>
            <ul className="warning-list memory-guidance-list">{response.data?.remembered_guidance?.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>
          </section>
        )}
        {analysis && <RebalancingAnalysisDetails analysis={analysis} />}
        {analysis && <RebalanceProposalDetails proposal={analysis} />}
        <section className="detail-block">
          <div className="section-label">ASSUMPTIONS</div>
          <ul className="warning-list">{response.data?.assumptions?.map((item) => <li key={item}>{item}</li>)}</ul>
        </section>
        {Boolean(response.warnings?.length) && (
          <section className="detail-block">
            <div className="section-label">WARNINGS</div>
            <ul className="warning-list">{response.warnings?.map((item) => <li key={item}>{item}</li>)}</ul>
          </section>
        )}
      </div>
      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <button type="button" className="secondary-action" onClick={onRemember} disabled={!canRemember || isSubmitting}>{isSubmitting ? 'Remembering…' : 'Remember my decision'}</button>
        <span>Remembers the last exchange, its draft changes and an analysis summary as guidance only.</span>
      </footer>
    </>
  );
}

function PlainAssistantDetails({ response, onCopy }: { response: AssistantResponse; onCopy: () => void }) {
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>Assistant reply</h2>
            <span className="ticker-pill">CHAT</span>
          </div>
          <div className="muted">Plain chat responses stay in the conversation.</div>
        </div>
        <span className={`status-pill ${toneClass(response.status ?? 'success')}`}>{response.status ?? 'Success'}</span>
      </div>
      <div className="single-view">
        <section className="detail-block hero-block">
          <div className="section-label">MESSAGE</div>
          <p>{response.message ?? response.follow_up_question ?? 'No message returned.'}</p>
        </section>
      </div>
      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <span>No structured agent UI was required.</span>
      </footer>
    </>
  );
}

function RebalancingRememberDetails({ response, onCopy }: { response: RebalancingRememberResponse; onCopy: () => void }) {
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>Remembered analysis</h2>
            <span className="ticker-pill">CHROMA</span>
          </div>
          <div className="muted">Client-scoped episodic guidance. It does not replace source-of-truth facts.</div>
        </div>
        <span className={`status-pill ${response.status === 'success' ? 'positive' : 'risk'}`}>{response.status ?? 'memory'}</span>
      </div>
      <div className="single-view">
        <section className="detail-block hero-block">
          <div className="section-label">EPISODIC MEMORY</div>
          <p>{response.message ?? 'Memory request completed.'}</p>
          <div className="pill-row">
            <span className="status-pill neutral">Append-only</span>
            <span className="status-pill neutral">Client scoped</span>
            <span className="status-pill neutral">Guidance only</span>
          </div>
        </section>
        {Boolean(response.warnings?.length) && (
          <section className="detail-block">
            <div className="section-label">WARNINGS</div>
            <ul className="warning-list">{response.warnings?.map((item) => <li key={item}>{item}</li>)}</ul>
          </section>
        )}
      </div>
      <footer className="summary-actions">
        <button onClick={onCopy}>Copy details</button>
        <span>Future rebalancing chat retrieves remembered episodes by selected client.</span>
      </footer>
    </>
  );
}

function SuccessDetails({
  result,
  card,
  earningsResponse,
  livePriceResponse,
  ratioRetrieverResponse,
  newsSentimentResponse,
  rebalancingResponse,
  rebalancingChatResponse,
  rebalancingRememberResponse,
  onRemember,
  canRememberRebalancing,
  isSubmitting,
  onCopy,
}: {
  result: unknown;
  card?: FundManagerCard;
  earningsResponse: EarningsResponse | null;
  livePriceResponse: LivePriceResponse | null;
  ratioRetrieverResponse: RatioRetrieverResponse | null;
  newsSentimentResponse: NewsSentimentResponse | null;
  rebalancingResponse: RebalancingBaselineResponse | null;
  rebalancingChatResponse: RebalancingChatResponse | null;
  rebalancingRememberResponse: RebalancingRememberResponse | null;
  onRemember: () => void;
  canRememberRebalancing: boolean;
  isSubmitting: boolean;
  onCopy: () => void;
}) {
  if (livePriceResponse?.result) {
    return <LivePriceDetails response={livePriceResponse} onCopy={onCopy} />;
  }

  if (ratioRetrieverResponse?.data) {
    return <RatioRetrieverDetails response={ratioRetrieverResponse} onCopy={onCopy} />;
  }

  if (newsSentimentResponse?.result) {
    return <NewsSentimentDetails response={newsSentimentResponse} onCopy={onCopy} />;
  }

  if (rebalancingResponse?.data) {
    return <RebalancingDetails response={rebalancingResponse} onCopy={onCopy} />;
  }

  if (rebalancingChatResponse?.data) {
    return (
      <RebalancingChatDetails
        response={rebalancingChatResponse}
        onRemember={onRemember}
        canRemember={canRememberRebalancing}
        isSubmitting={isSubmitting}
        onCopy={onCopy}
      />
    );
  }

  if (rebalancingRememberResponse) {
    return <RebalancingRememberDetails response={rebalancingRememberResponse} onCopy={onCopy} />;
  }

  const plainAssistantResponse = rebalancingResponse || rebalancingChatResponse || rebalancingRememberResponse ? null : asAssistantResponse(result);
  if (plainAssistantResponse && !card) {
    return <PlainAssistantDetails response={plainAssistantResponse} onCopy={onCopy} />;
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
          <div className="news-list">
            {articles.length === 0 && <p className="empty-state-copy">No qualifying news passed the quality gate. Market impact is unavailable until qualifying evidence exists.</p>}
            {articles.map((article, index) => (
              <article className="news-card" key={`${article.url ?? article.title}-${index}`}>
                <div className="news-card-head">
                  <span className="news-dot" aria-hidden="true" />
                  <div>
                    <h3>{article.title ?? 'News article'}</h3>
                    <p className="news-summary">{article.summary ?? 'No summary returned.'}</p>
                  </div>
                </div>

                <div className="news-meta-grid">
                  <div>
                    <span>Source</span>
                    <b>{article.source ?? 'Unknown source'}</b>
                  </div>
                  {article.found_via && (
                    <div>
                      <span>Found via</span>
                      <b>{providerLabel(article.found_via)}</b>
                    </div>
                  )}
                  {article.published_at && (
                    <div>
                      <span>Published</span>
                      <b>{article.published_at}</b>
                    </div>
                  )}
                  {article.quality?.score !== undefined && (
                    <div>
                      <span>Quality</span>
                      <b>{article.quality.score.toFixed(2)}</b>
                    </div>
                  )}
                </div>

                {article.impact && (
                  <div className="news-impact-panel">
                    <span className={`status-pill ${impactClass(article.impact.label)}`}>{impactLabel(article.impact.label)}</span>
                    <p>{article.impact.rationale ?? 'No impact rationale returned.'}</p>
                  </div>
                )}

                {article.quality?.rationale && (
                  <p className="news-rationale"><b>Quality rationale:</b> {article.quality.rationale}</p>
                )}
                {article.url && <a className="news-link" href={article.url} target="_blank" rel="noreferrer">Open article</a>}
              </article>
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
  const result = response.data;
  return (
    <>
      <div className="card-header">
        <div>
          <div className="company-row">
            <h2>{result?.company ?? result?.ticker ?? 'Ratio retriever'}</h2>
            <span className="ticker-pill">{result?.ticker ?? 'RATIO'}</span>
          </div>
          <div className="muted">Latest annual ratios{result?.fiscal_year ? ` · FY${result.fiscal_year}` : ''}</div>
        </div>
        <span className={`status-pill ${toneClass(response.status ?? 'success')}`}>{response.status ?? 'Success'}</span>
      </div>

      <div className="single-view">
        <section className="detail-block hero-block">
          <div className="section-label">RATIO SUMMARY</div>
          <h3>{response.message ?? 'Latest annual ratios returned.'}</h3>
          <div className="pill-row">
            <span className="status-pill neutral">Period: annual</span>
            <span className="status-pill neutral">Date: {result?.period_date ?? 'Unknown'}</span>
            <span className="status-pill neutral">Source: {result?.source ?? 'unknown'}</span>
          </div>
        </section>

        {RATIO_SECTIONS.map((section) => (
          <RatioSection
            key={section.title}
            title={section.title}
            values={Object.fromEntries(section.fields.map((field) => [field, result?.[field] as number | null | undefined]))}
          />
        ))}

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
            <li>For rebalancing, verify company names, exact share math, portfolio totals, and target weights.</li>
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
