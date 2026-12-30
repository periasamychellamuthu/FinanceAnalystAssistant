const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:5101';

export type PeriodType =
  | 'latest'
  | 'latest_in_fiscal_year'
  | 'all_in_fiscal_year'
  | 'specific_year'
  | 'specific_quarter';

export type FiscalQuarter = 'Q1' | 'Q2' | 'Q3' | 'Q4';

export interface EarningsCallSummariserPayload {
  query?: string;
  company_name?: string;
  ticker?: string;
  period?: {
    type: PeriodType;
    fiscal_year?: number;
    fiscal_quarter?: FiscalQuarter;
  };
}

export interface AssistantQueryPayload {
  query: string;
}

export interface RebalancingChatTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface RebalancingChatPayload {
  client_id: RebalancingClientId;
  query: string;
  // Only the last 10 turns are sent; the server caps it again.
  history: RebalancingChatTurn[];
}

// "Remember my decision": the last exchange and the draft changes it made.
export interface RebalancingRememberPayload {
  client_id: RebalancingClientId;
  user_message: string;
  assistant_reply: string;
  applied_changes: string[];
}

export interface LivePricePayload {
  ticker: string;
  company_name?: string;
}

export interface RatioRetrieverPayload {
  ticker: string;
  company_name?: string;
}

export interface NewsSentimentPayload {
  company_name: string;
  news_count?: number;
}

export interface PreciseHoldingPayload {
  company_name: string;
  shares: string;
  price: string;
  market_value: string;
  sector: string;
  resolved_ticker?: string;
  resolved_company_name?: string;
}

export interface SectorWeightPayload {
  sector: string;
  weight_percent: string;
}

export type RebalancingClientId = 'client_alpha' | 'client_bravo' | 'client_charlie' | 'client_delta' | 'client_echo';

export interface RebalancingBaselinePayload {
  client_id: RebalancingClientId;
  portfolio_name: string;
  currency: 'USD';
  total_portfolio_value: string;
  cash_amount: string;
  holdings: PreciseHoldingPayload[];
  target_sector_weights: SectorWeightPayload[];
  wishlist_tickers: string[];
  // Hard constraints
  max_sector_weight_percent?: string;
  min_defensive_sector_weight_percent?: string;
  max_single_ticker_weight_percent?: string;
  liquidity_bucket_amount?: string;
  defensive_sectors: string[];
  macro_flags: string[];
  short_term_liquidity_need?: string;
}

export async function fetchHealth(): Promise<unknown> {
  const response = await fetch(`${API_BASE_URL}/health`);
  if (!response.ok) {
    throw new Error(`Health check failed: ${response.status}`);
  }
  return response.json();
}

async function postJson(path: string, payload: unknown): Promise<unknown> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  const body = await response.json();
  if (!response.ok) {
    throw new Error(JSON.stringify(body, null, 2));
  }
  return body;
}

export async function summariseEarningsCall(
  payload: EarningsCallSummariserPayload,
): Promise<unknown> {
  return postJson('/api/agents/earnings-call-summariser', payload);
}

export async function queryAssistant(payload: AssistantQueryPayload): Promise<unknown> {
  return postJson('/api/assistant/query', payload);
}

export async function fetchLivePrice(payload: LivePricePayload): Promise<unknown> {
  return postJson('/api/agents/live-price', payload);
}

export async function fetchRatios(payload: RatioRetrieverPayload): Promise<unknown> {
  return postJson('/api/agents/ratio-retriever', payload);
}

export async function fetchNewsSentiment(payload: NewsSentimentPayload): Promise<unknown> {
  return postJson('/api/agents/news-sentiment', payload);
}

const REBALANCING_PATH = '/api/agents/rebalancing-assistant';

// UI-only fields (resolved ticker/company) are never sent to the backend.
function toRebalancingRequest(payload: RebalancingBaselinePayload) {
  return {
    ...payload,
    holdings: payload.holdings.map(({ resolved_ticker: _resolvedTicker, resolved_company_name: _resolvedCompanyName, ...holding }) => holding),
  };
}

async function requestJson(method: 'GET' | 'PUT' | 'DELETE' | 'POST', path: string, payload?: unknown): Promise<unknown> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: payload === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(JSON.stringify(body, null, 2));
  }
  return body;
}

// Current Investment
export async function acceptRebalancingBaseline(payload: RebalancingBaselinePayload): Promise<unknown> {
  return postJson(`${REBALANCING_PATH}/baseline`, toRebalancingRequest(payload));
}

// Planned Investment (draft)
export async function getRebalancingDraft(clientId: RebalancingClientId): Promise<unknown> {
  return requestJson('GET', `${REBALANCING_PATH}/${clientId}/draft`);
}

export async function copyCurrentToRebalancingDraft(clientId: RebalancingClientId): Promise<unknown> {
  return requestJson('POST', `${REBALANCING_PATH}/${clientId}/draft/copy-from-current`);
}

export async function saveRebalancingDraft(payload: RebalancingBaselinePayload): Promise<unknown> {
  return requestJson('PUT', `${REBALANCING_PATH}/${payload.client_id}/draft`, toRebalancingRequest(payload));
}

export async function discardRebalancingDraft(clientId: RebalancingClientId): Promise<unknown> {
  return requestJson('DELETE', `${REBALANCING_PATH}/${clientId}/draft`);
}

export async function markRebalancingDraftExecuted(clientId: RebalancingClientId): Promise<unknown> {
  return requestJson('POST', `${REBALANCING_PATH}/${clientId}/draft/mark-executed`);
}

export async function chatRebalancingAssistant(payload: RebalancingChatPayload): Promise<unknown> {
  return postJson('/api/agents/rebalancing-assistant/chat', payload);
}

export async function rememberRebalancingAnalysis(payload: RebalancingRememberPayload): Promise<unknown> {
  return postJson('/api/agents/rebalancing-assistant/remember', payload);
}

export async function clearRebalancingMemory(clientId: RebalancingClientId): Promise<unknown> {
  return requestJson('DELETE', `${REBALANCING_PATH}/${clientId}/memory`);
}

