import { FormEvent, useEffect, useMemo, useState } from 'react';
import {
  fetchHealth,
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
type Entrypoint = 'assistant' | 'earnings';
type AnyRecord = Record<string, unknown>;

interface StructuredBullet {
  title?: string;
  detail?: string;
  evidence_refs?: string[];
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
  provider_trace?: unknown[];
}

interface AssistantResponse {
  status?: string;
  message?: string;
  follow_up_question?: string;
  earnings_call_response?: EarningsResponse;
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
  return response.earnings_call_response ?? (value as EarningsResponse);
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
  const [periodType, setPeriodType] = useState<PeriodType>('latest');
  const [fiscalYear, setFiscalYear] = useState('');
  const [fiscalQuarter, setFiscalQuarter] = useState<FiscalQuarter>('Q1');
  const [result, setResult] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isChatResultExpanded, setIsChatResultExpanded] = useState(false);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch((err: unknown) => setHealth({ status: 'unavailable', detail: String(err) }));
  }, []);

  const assistantResponse = useMemo(() => asAssistantResponse(result), [result]);
  const earningsResponse = useMemo(() => asEarningsResponse(result), [result]);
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
            <button className={entrypoint === 'earnings' ? 'active' : ''} onClick={() => setEntrypoint('earnings')}>Direct</button>
          </div>
          <p>Auto lets the orchestrator pick tools. Direct talks to the earnings agent.</p>
        </div>

        <div className="side-block">
          <div className="side-label">AGENTS</div>
          <div className={`agent-item active ${error ? 'agent-error' : ''}`}><span>📄</span><b>Earnings</b><em>{error ? 'Error' : 'Live'}</em></div>
          <div className="agent-item"><span>📈</span><b>Live price</b><em>Soon</em></div>
          <div className="agent-item"><span>%</span><b>Ratios</b><em>Soon</em></div>
          <div className="agent-item"><span>📰</span><b>News</b><em>Soon</em></div>
        </div>

        <div className="health-card">
          <div className="side-label">SYSTEM</div>
          <div className="status-dot-row"><span className={`dot ${healthStatus === 'ok' ? 'green' : 'amber'}`} />API {healthStatus}</div>
          <div className="muted">Gemini + Alpha Vantage</div>
        </div>
      </aside>

      <section className={`chat-pane ${hasDrawerContent && isDrawerOpen ? 'drawer-open' : ''}`}>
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

          {!result && !error && (
            <div className="assistant-message">
              <div className="message-label blue"><span />Orchestrator</div>
              <p>Ask for an earnings-call summary and I will route it to the right tool.</p>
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
          <div className="composer">
            <input
              aria-label="Message the orchestrator"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Ask anything, for example: earnings call summary for Microsoft"
            />
            <button type="submit" disabled={isSubmitting} aria-label="Send message">
              {isSubmitting ? '…' : '➜'}
            </button>
          </div>
        </form>
      </section>

      {hasDrawerContent && (
        <button
          className={`drawer-toggle ${isDrawerOpen ? 'open' : ''}`}
          onClick={() => setIsDrawerOpen((value) => !value)}
          aria-label={isDrawerOpen ? 'Collapse result slider' : 'Expand result slider'}
        >
          {isDrawerOpen ? '›' : '‹'}
        </button>
      )}

      {hasDrawerContent && (
        <ResultDrawer
          isOpen={isDrawerOpen}
          error={error}
          result={result}
          card={card}
          earningsResponse={earningsResponse}
          onCopy={copyJson}
        />
      )}
    </main>
  );
}

function ResultDrawer({
  isOpen,
  error,
  result,
  card,
  earningsResponse,
  onCopy,
}: {
  isOpen: boolean;
  error: string | null;
  result: unknown;
  card?: FundManagerCard;
  earningsResponse: EarningsResponse | null;
  onCopy: () => void;
}) {
  return (
    <aside className={`result-drawer ${isOpen ? 'open' : ''}`}>
      <div className="summary-card">
        {error ? (
          <ErrorDetails error={error} onCopy={onCopy} />
        ) : (
          <SuccessDetails result={result} card={card} earningsResponse={earningsResponse} onCopy={onCopy} />
        )}
      </div>
    </aside>
  );
}

function SuccessDetails({
  result,
  card,
  earningsResponse,
  onCopy,
}: {
  result: unknown;
  card?: FundManagerCard;
  earningsResponse: EarningsResponse | null;
  onCopy: () => void;
}) {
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
