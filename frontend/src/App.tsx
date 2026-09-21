import { FormEvent, useEffect, useState } from "react";
import { ArrowUp, BarChart3, Database, Gauge, LoaderCircle, Plus, ShieldCheck, Sparkles, ChevronLeft, ChevronRight, Activity, MapPin } from "lucide-react";
import GovernedAnalytics from "./GovernedAnalytics";
import AppTour, { useTour } from "./AppTour";

// ── Number formatting ─────────────────────────────────────────────────────────
// Detects large numeric values and renders them as T / B / M / K so raw
// numbers like 5430469098530.39 display as "5.43T" in result tables.
export function formatValue(raw: unknown): string {
  if (raw === null || raw === undefined) return "";
  const str = String(raw);
  const num = Number(str);
  if (!isNaN(num) && str.trim() !== "" && !/^\d{4}$/.test(str.trim())) {
    const abs = Math.abs(num);
    const sign = num < 0 ? "-" : "";
    if (abs >= 1_000_000_000_000) return `${sign}${(abs / 1_000_000_000_000).toFixed(2)}T`;
    if (abs >= 1_000_000_000) return `${sign}${(abs / 1_000_000_000).toFixed(2)}B`;
    if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(2)}M`;
    if (abs >= 10_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
    // Smaller numbers: show up to 2 decimal places, drop trailing zeros
    return num % 1 !== 0 ? num.toFixed(2) : str;
  }
  return str;
}

export type ChatResponse = {
  session_id: string;
  insight: string;
  generated_sql?: string;
  validated_sql?: string;
  validation: { valid: boolean; errors: string[]; warnings: string[] };
  cost_estimate?: { estimated: boolean; gigabytes?: number; approved: boolean; error?: string };
  result?: { columns: string[]; rows: Record<string, unknown>[]; row_count: number };
  status: "answered" | "approval_required" | "generated" | "failed";
};

type Turn = { question: string; answer: ChatResponse };

type HistoryMessage = {
  role: "user" | "assistant";
  content: string;
  generated_sql: string | null;
  validated_sql: string | null;
  status: ChatResponse["status"] | null;
  cost_gb: number | null;
  row_count: number | null;
};

const SESSION_STORAGE_KEY = "supply-chain-ontology.session_id";
const API_BASE = import.meta.env.VITE_API_URL || "";

const suggestions = [
  "Show me total store revenue by month in 2001",
  "Top 10 product categories by total store revenue in 2001",
  "Top 5 stores by total units sold in 2001",
  "Total net profit grouped by state in 2001",
  "Top 10 item brands by total revenue in 2001",
];

function getOrCreateSessionId(): string {
  const existing = localStorage.getItem(SESSION_STORAGE_KEY);
  if (existing) return existing;
  const created = crypto.randomUUID();
  localStorage.setItem(SESSION_STORAGE_KEY, created);
  return created;
}

function turnsFromHistory(sessionId: string, messages: HistoryMessage[]): Turn[] {
  const turns: Turn[] = [];
  let pendingQuestion: string | null = null;
  for (const message of messages) {
    if (message.role === "user") {
      pendingQuestion = message.content;
      continue;
    }
    if (pendingQuestion === null) continue;
    turns.push({
      question: pendingQuestion,
      answer: {
        session_id: sessionId,
        insight: message.content,
        generated_sql: message.generated_sql ?? undefined,
        validated_sql: message.validated_sql ?? undefined,
        validation: { valid: true, errors: [], warnings: [] },
        cost_estimate: message.cost_gb != null
          ? { estimated: true, gigabytes: message.cost_gb, approved: true }
          : undefined,
        result: message.row_count != null
          ? { columns: [], rows: [], row_count: message.row_count }
          : undefined,
        status: message.status ?? "answered",
      },
    });
    pendingQuestion = null;
  }
  return turns;
}

import Dashboard from "./Dashboard";

export default function App() {
  const [sessionId, setSessionId] = useState(getOrCreateSessionId);
  const [currentView, setCurrentView] = useState<"chat" | "dashboard" | "analytics">("chat");
  const [fastMode, setFastMode] = useState(true);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [error, setError] = useState("");
  const { isOpen: tourOpen, startTour, closeTour } = useTour();

  useEffect(() => {
    let cancelled = false;
    setHistoryLoaded(false);
    fetch(`${API_BASE}/api/sessions/${sessionId}/history`)
      .then((response) => (response.ok ? response.json() : { messages: [] }))
      .then((payload: { messages: HistoryMessage[] }) => {
        if (cancelled) return;
        setTurns(turnsFromHistory(sessionId, payload.messages ?? []));
      })
      .catch(() => {
        if (!cancelled) setTurns([]);
      })
      .finally(() => {
        if (!cancelled) setHistoryLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!question.trim() || busy) return;
    const asked = question;
    setBusy(true); setError(""); setQuestion("");
    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: asked, session_id: sessionId, execute: true, fast_mode: fastMode }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "The request failed.");
      setTurns((current) => [...current, { question: asked, answer: payload }]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The request failed.");
    } finally { setBusy(false); }
  }

  function startNewChat() {
    const created = crypto.randomUUID();
    localStorage.setItem(SESSION_STORAGE_KEY, created);
    setSessionId(created);
    setTurns([]);
    setError("");
  }

  return <main className={`app-shell ${sidebarCollapsed ? 'collapsed' : ''}`}>
    {/* ── Product Tour Overlay ── */}
    <AppTour isOpen={tourOpen} onClose={closeTour} />

    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark"><span style={{ fontWeight: 900, fontSize: '14px', letterSpacing: '-1px' }}>3M</span></span>
        <span className="brand-text">3M Ontologist</span>
        <button className="sidebar-toggle" onClick={() => setSidebarCollapsed(!sidebarCollapsed)}>
          {sidebarCollapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </div>

      <nav className="side-nav">
        <button data-tour="nav-chat" className={`nav-btn ${currentView === "chat" ? "active" : ""}`} onClick={() => setCurrentView("chat")}>
          <Database size={16} /> <span className="nav-text">AI Chat</span>
        </button>
        <button data-tour="nav-dashboard" className={`nav-btn ${currentView === "dashboard" ? "active" : ""}`} onClick={() => setCurrentView("dashboard")}>
          <BarChart3 size={16} /> <span className="nav-text">Dashboard</span>
        </button>
        <button data-tour="nav-analytics" className={`nav-btn ${currentView === "analytics" ? "active" : ""}`} onClick={() => setCurrentView("analytics")}>
          <Activity size={16} /> <span className="nav-text">Governed Analytics</span>
        </button>
      </nav>

      <div className="side-copy"><span className="eyebrow">SUPPLY CHAIN ONTOLOGY</span><h1>Ask the<br /><em>warehouse.</em></h1><p>Grounded answers from TPC-DS SF100TCL, protected by a cost-aware execution path.</p></div>
      <button className="new-chat" onClick={startNewChat}>
        <Plus size={14} /> {currentView === "chat" ? "New chat" : "Reset view"}
      </button>
      <button className="tour-replay-btn" onClick={startTour} title="Replay product tour">
        <MapPin size={13} /> <span className="nav-text">Product tour</span>
      </button>
      <div className="side-status"><span className="pulse" /> <span>Semantic view online</span><small>RETAIL_SALES_SPIKE</small></div>
      <div className="side-footer"><span>METADATA</span><strong>SUPPLY_CHAIN_ONTOLOGY_METADATA</strong><span>DATA SOURCE</span><strong>SNOWFLAKE_SAMPLE_DATA</strong></div>
    </aside>
    <section className="workspace">
      <header className="topbar">
        <div>
          <span className="eyebrow">
            {currentView === "analytics" ? "GOVERNED ONTOLOGY" : currentView === "dashboard" ? "EXECUTIVE DASHBOARD" : "ANALYTICS CONSOLE"}
          </span>
          <h2>
            {currentView === "analytics" ? "Governed Analytics" : currentView === "dashboard" ? "Live Insights" : "Retail intelligence"}
          </h2>
        </div>

        <div className="top-meta">
          <button
            data-tour="fast-mode-toggle"
            className={`fast-mode-toggle ${fastMode ? 'active' : ''}`}
            onClick={() => setFastMode(!fastMode)}
            title={fastMode ? "Fast Mode: Queries 10GB sample for instant prototyping" : "Deep Mode: Queries full 100GB database"}
          >
            {fastMode ? '⚡ Fast Mode' : '🐌 100GB Mode'}
          </button>
          <span><ShieldCheck size={15} /> Cortex guarded</span>
          <span><Database size={15} /> SF100TCL</span>
        </div>
      </header>
      <div className="content">
        {currentView === "analytics" ? (
          <GovernedAnalytics
            onSelectQuery={(q) => {
              setQuestion(q);
              setCurrentView("chat");
            }}
          />
        ) : currentView === "dashboard" ? (
          <Dashboard
            key={sessionId}
            sessionId={sessionId}
            fastMode={fastMode}
            onSelectQuery={(q) => {
              setQuestion(q);
              setCurrentView("chat");
            }}
          />
        ) : (
          <>
            {turns.length === 0 && <>
              <section className="intro"><div className="intro-icon"><BarChart3 size={22} /></div><div><p className="eyebrow">NATURAL LANGUAGE QUERY</p><h3>What would you like to understand?</h3><p>Ask about sales, returns, inventory, customers, or trends. Every generated statement is validated before it can reach Snowflake.</p></div></section>
              <div className="suggestions">{suggestions.map((item) => <button key={item} onClick={() => setQuestion(item)}>{item}<ArrowUp size={14} /></button>)}</div>
            </>}
            {historyLoaded && turns.map((turn, index) => (
              <div className="turn" key={index}>
                <p className="question-echo">{turn.question}</p>
                <Answer answer={turn.answer} />
              </div>
            ))}
            <form className="query-box" onSubmit={submit}><textarea value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a question about your retail data..." rows={3} /><div className="query-actions"><span>Read-only analysis · 10 GB cost threshold</span><button className="send" type="submit" disabled={busy || !question.trim()}>{busy ? <LoaderCircle className="spin" size={18} /> : <ArrowUp size={18} />}<span>{busy ? "Thinking" : "Ask 3M Ontologist"}</span></button></div></form>
            {error && <div className="notice error">{error}</div>}
            {busy && <div className="thinking"><LoaderCircle className="spin" size={18} /><span>Analysing your question...</span></div>}
          </>
        )}
      </div>
    </section>
  </main>;
}

function Answer({ answer }: { answer: ChatResponse }) {
  const rows = answer.result?.rows ?? [];

  // Log internal execution metadata to the browser console instead of
  // cluttering the UI with scan sizes, guard status, and row counts.
  if (answer.cost_estimate) {
    console.group("[3M Ontologist] Query execution metadata");
    console.log("Status       :", answer.status);
    console.log("Estimated GB :", answer.cost_estimate.gigabytes?.toFixed(2) ?? "n/a");
    console.log("Guard status :", answer.cost_estimate.approved ? "Approved" : "Blocked");
    console.log("Rows returned:", answer.result?.row_count ?? "Pending");
    console.groupEnd();
  }

  return <section className="answer">
    <div className="answer-head"><div><span className="eyebrow">3M ONTOLOGIST RESPONSE</span><h3>{answer.status === "approval_required" ? "Approval needed" : "Analysis complete"}</h3></div><span className={`status ${answer.status}`}><Gauge size={14} /> {answer.status.replace("_", " ")}</span></div>
    <p className="insight">{answer.insight}</p>
    {answer.validation.warnings.length > 0 && <div className="notice">{answer.validation.warnings.join(" ")}</div>}
    {answer.validated_sql && <details><summary>View validated SQL</summary><pre>{answer.validated_sql}</pre></details>}
    {rows.length > 0 && <div className="table-wrap"><table><thead><tr>{answer.result?.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={index}>{answer.result?.columns.map((column) => <td key={column}>{formatValue(row[column])}</td>)}</tr>)}</tbody></table></div>}
    {answer.result && answer.result.row_count > 0 && rows.length === 0 && (
      <div className="notice">
        <strong>Data archived</strong>: {answer.result.row_count} rows were returned, but table data is not saved across page reloads to conserve space. Ask this question again to view the data.
      </div>
    )}
  </section>;
}