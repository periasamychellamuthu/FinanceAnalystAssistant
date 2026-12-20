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

