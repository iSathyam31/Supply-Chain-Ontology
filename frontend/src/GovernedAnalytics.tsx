import { useState, useEffect } from "react";
import { Calendar, X, Sparkles, Database, ShieldCheck, CheckCircle2, RefreshCw, AlertTriangle, Loader2 } from "lucide-react";

const API_BASE = import.meta.env.VITE_API_URL || "";

// ── Types ─────────────────────────────────────────────────────────────────── //
export interface GovernedMetric {
  id: string;
  name: string;
  code: string;
  status: "PASS" | "FAIL" | "WARN";
  targetStatus?: string;
  value: string;
  target?: string;
  forwardOutlook: string;
  outlookDetails: string;
  pop: string;
  yoy: string;
  sparkline: number[];
  targetValue?: number;
  targetLabel?: string;
  description: string;
  tags: string[];
  query: string;
  sqlFormula: string;
}

interface CanonicalApiResponse {
  period: string;
  as_of: string;
  governed_metrics_count: number;
  drift_test_status: string;
  ontology_entities: number;
  personas_count: number;
  open_commitments: number;
  metrics: any[];
}

function mapMetric(m: any): GovernedMetric {
  return {
    id: m.id,
    name: m.name,
    code: m.code,
    status: m.status,
    targetStatus: m.target_status,
    value: m.value,
    target: m.target,
    forwardOutlook: m.forward_outlook,
    outlookDetails: m.outlook_details,
    pop: m.pop,
    yoy: m.yoy,
    sparkline: m.sparkline,
    targetValue: m.target_value,
    targetLabel: m.target_label,
    description: m.description,
    tags: m.tags,
    query: m.query,
    sqlFormula: m.sql_formula,
  };
}

// ── Main Component ─────────────────────────────────────────────────────────── //
export default function GovernedAnalytics({
  onSelectQuery,
}: {
  onSelectQuery?: (query: string) => void;
}) {
  const [activeModal, setActiveModal] = useState<GovernedMetric | null>(null);
  const [metricsList, setMetricsList] = useState<GovernedMetric[]>([]);
  const [apiMeta, setApiMeta] = useState<Omit<CanonicalApiResponse, "metrics"> | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error" | "unavailable" | "timeout">("loading");
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [retryCountdown, setRetryCountdown] = useState<number>(0);

  const fetchMetrics = () => {
    setLoadState("loading");
    setErrorMsg("");
    setRetryCountdown(0);
    fetch(`${API_BASE}/api/dashboard/canonical-metrics`)
      .then(async (res) => {
        // Try to extract the FastAPI detail field from error responses
        const getDetail = async (): Promise<string> => {
          try {
            const j = await res.clone().json();
            return j?.detail ?? (await res.text()) ?? "";
          } catch {
            return (await res.text().catch(() => ""));
          }
        };

        if (!res.ok) {
          const detail = await getDetail();
          if (res.status === 503) {
            // Credentials missing / connector not installed
            setLoadState("unavailable");
            setErrorMsg(detail || "Snowflake credentials are not configured.");
          } else if (res.status === 504) {
            // Query timed out — warehouse was resuming; auto-retry in 12s
            setLoadState("timeout");
            setErrorMsg(detail || "Query timed out. The warehouse may be cold-starting.");
            // Auto-retry countdown
            let secs = 12;
            setRetryCountdown(secs);
            const tick = setInterval(() => {
              secs -= 1;
              setRetryCountdown(secs);
              if (secs <= 0) {
                clearInterval(tick);
                fetchMetrics();
              }
            }, 1000);
          } else {
            // 500 or other — show the real backend message
            setLoadState("error");
            setErrorMsg(detail || `HTTP ${res.status} — unexpected error.`);
          }
          return;
        }

        const data: CanonicalApiResponse = await res.json();
        const mapped = data.metrics.map(mapMetric);
        setMetricsList(mapped);
        setApiMeta({
          period: data.period,
          as_of: data.as_of,
          governed_metrics_count: data.governed_metrics_count,
          drift_test_status: data.drift_test_status,
          ontology_entities: data.ontology_entities,
          personas_count: data.personas_count,
          open_commitments: data.open_commitments,
        });
        setLoadState("success");
      })
      .catch((err) => {
        setLoadState("error");
        setErrorMsg(String(err));
      });
  };

  useEffect(() => {
    fetchMetrics();
  }, []);

  const period = apiMeta?.period ?? "Year 2001 — TPCDS_SF100TCL";
  const asOf   = apiMeta?.as_of ?? "2001-12-31";

  return (
    <div className="governed-analytics-root">
      {/* ── Header Card ── */}
      <header className="gov-analytics-header">
        {/* Left: title + description */}
        <div className="gov-title-block">
          <div className="gov-title-row">
            <h2>TPC-DS SF100TCL Governed Analytics</h2>
            {loadState === "success" && (
              <span className="gov-live-badge">
                <span className="live-dot" />
                LIVE
              </span>
            )}
            {loadState === "loading" && (
              <span className="gov-loading-badge">
                <Loader2 size={10} className="badge-spinner" />
                QUERYING
              </span>
            )}
          </div>
          <p>
            Six live metrics from <code className="inline-code">TPCDS_SF100TCL</code> via 1% block sampling — results cached for 1 hr.
          </p>


          {/* Bottom status strip */}
          <div className="gov-header-strip">
            <span className="strip-item">
              <span className="strip-dot" />
              TPCDS_SF100TCL
            </span>
            <span className="strip-sep">·</span>
            <span className="strip-item">D_YEAR = 2001</span>
            <span className="strip-sep">·</span>
            <span className="strip-item">TABLESAMPLE SYSTEM (1)</span>
            <span className="strip-sep">·</span>
            <span className="strip-item">~1 GB scanned · sums ×100 extrapolated</span>
          </div>

        </div>

        {/* Right: compact controls panel */}
        <div className="gov-controls-panel">
          <div className="gov-control-row">
            <span className="gov-ctrl-label">DATASET</span>
            <div className="gov-select-wrapper">
              <select value="TPCDS_SF100TCL" onChange={() => {}}>
                <option value="TPCDS_SF100TCL">TPCDS_SF100TCL (SF100)</option>
              </select>
            </div>
          </div>

          <div className="gov-control-row">
            <span className="gov-ctrl-label">AS OF</span>
            <div className="gov-date-wrapper">
              <input type="date" value={asOf} readOnly />
              <Calendar size={13} className="gov-calendar-icon" />
            </div>
          </div>

          <p className="gov-period-subtext">{period}</p>

          <button
            className={`gov-refresh-btn ${loadState === "loading" ? "loading" : ""}`}
            onClick={fetchMetrics}
            disabled={loadState === "loading"}
            title="Re-run all 5 Snowflake queries"
          >
            <RefreshCw size={12} className={loadState === "loading" ? "spinning" : ""} />
            {loadState === "loading" ? "Querying…" : "Refresh"}
          </button>
        </div>
      </header>


      {/* ── Loading / Timeout / Error States ── */}
      {loadState === "loading" && (
        <div className="gov-loading-state">
          <Loader2 size={28} className="gov-spinner" />
          <div>
            <p className="gov-loading-title">Querying Snowflake TPCDS_SF100TCL…</p>
            <p className="gov-loading-sub">
              Running 5 parallel SQL queries using{" "}
              <code style={{ color: "#38bdf8", fontSize: "11px" }}>TABLESAMPLE SYSTEM (1)</code> across
              STORE_SALES, STORE_RETURNS, CATALOG_SALES, WEB_SALES, and INVENTORY (~1 GB scanned).
              First run may take 10–30s if the warehouse is resuming — results are cached for 1 hour.
            </p>
          </div>
        </div>
      )}

      {loadState === "timeout" && (
        <div className="gov-timeout-state">
          <div className="gov-timeout-icon">
            <RefreshCw size={22} />
          </div>
          <div>
            <p className="gov-error-title" style={{ color: "#fbbf24" }}>Warehouse Resuming…</p>
            <p className="gov-error-sub">
              The Snowflake warehouse was cold-starting and the query exceeded the timeout.
              This is normal after a period of inactivity. Auto-retrying in{" "}
              <strong style={{ color: "#f8fafc" }}>{retryCountdown}s</strong>…
            </p>
            <p className="gov-error-sub" style={{ fontSize: "11px", fontFamily: "'DM Mono', monospace", color: "#475569", marginTop: "4px" }}>
              {errorMsg}
            </p>
            <button className="gov-retry-btn" style={{ borderColor: "rgba(234,179,8,0.3)", color: "#fbbf24" }} onClick={fetchMetrics}>
              <RefreshCw size={13} /> Retry Now
            </button>
          </div>
        </div>
      )}

      {loadState === "unavailable" && (
        <div className="gov-error-state">
          <AlertTriangle size={28} className="gov-error-icon" />
          <div>
            <p className="gov-error-title">Snowflake Not Configured</p>
            <p className="gov-error-sub">
              The backend could not connect to Snowflake. Ensure{" "}
              <code style={{ color: "#38bdf8", fontSize: "11px" }}>SNOWFLAKE_ACCOUNT</code>,{" "}
              <code style={{ color: "#38bdf8", fontSize: "11px" }}>SNOWFLAKE_USER</code>, and{" "}
              <code style={{ color: "#38bdf8", fontSize: "11px" }}>SNOWFLAKE_PASSWORD</code>{" "}
              are set in your <code style={{ color: "#38bdf8", fontSize: "11px" }}>.env</code> file and the warehouse is running.
            </p>
            {errorMsg && (
              <p className="gov-error-sub" style={{ fontSize: "11px", fontFamily: "'DM Mono', monospace", color: "#475569", marginTop: "4px" }}>
                {errorMsg}
              </p>
            )}
            <button className="gov-retry-btn" onClick={fetchMetrics}>
              <RefreshCw size={13} /> Retry
            </button>
          </div>
        </div>
      )}

      {loadState === "error" && (
        <div className="gov-error-state">
          <AlertTriangle size={28} className="gov-error-icon" />
          <div>
            <p className="gov-error-title">Query Error</p>
            <p className="gov-error-sub">
              {errorMsg || "An unexpected error occurred while fetching governed metrics."}
            </p>
            <button className="gov-retry-btn" onClick={fetchMetrics}>
              <RefreshCw size={13} /> Retry
            </button>
          </div>
        </div>
      )}

      {/* ── Governance System KPI Row (5 Cards) ── */}
      {loadState === "success" && apiMeta && (
        <>
          <div className="gov-summary-grid">
            <div className="gov-summary-card">
              <span className="gov-card-label">LIVE METRICS</span>
              <div className="gov-card-value">{apiMeta.governed_metrics_count}</div>
              <p className="gov-card-subtext">
                {apiMeta.governed_metrics_count} real SQL aggregates computed from TPC-DS fact tables
              </p>
            </div>

            <div className="gov-summary-card">
              <span className="gov-card-label">DRIFT TEST</span>
              <div className="gov-card-value text-pass-glow">
                <span className="pass-pill">{apiMeta.drift_test_status}</span>
              </div>
              <p className="gov-card-subtext">All metrics returned non-null values from Snowflake</p>
            </div>

            <div className="gov-summary-card">
              <span className="gov-card-label">CHANNELS</span>
              <div className="gov-card-value">
                3 <span className="unit">channels</span>
              </div>
              <p className="gov-card-subtext">Store, Catalog, and Web channels across TPCDS_SF100TCL</p>
            </div>

            <div className="gov-summary-card">
              <span className="gov-card-label">FACT TABLES</span>
              <div className="gov-card-value">{apiMeta.ontology_entities}</div>
              <p className="gov-card-subtext">
                STORE_SALES, STORE_RETURNS, CATALOG_SALES, WEB_SALES, INVENTORY + 6 dimensions
              </p>
            </div>

            <div className="gov-summary-card">
              <span className="gov-card-label">WEB REV ($M)</span>
              <div className="gov-card-value">{apiMeta.open_commitments.toLocaleString()}</div>
              <p className="gov-card-subtext">
                Web channel 2001 gross revenue in $M — from WS_EXT_SALES_PRICE, year 2001
              </p>
            </div>
          </div>

          {/* ── Section Header ── */}
          <div className="gov-section-divider">
            <h3>Canonical metric values</h3>
            <span className="gov-section-subtext">
              {period} · D_YEAR = 2001 · 12 months grouped by D_MOY · future-dated rows excluded
            </span>
          </div>

          {/* ── 6 Canonical Metric Cards Grid ── */}
          <div className="gov-metrics-grid">
            {metricsList.map((metric) => (
              <MetricCard
                key={metric.id}
                metric={metric}
                onOpenDetails={() => setActiveModal(metric)}
                onRunQuery={() => onSelectQuery?.(metric.query)}
              />
            ))}
          </div>
        </>
      )}

      {/* ── Metric Details Modal ── */}
      {activeModal && (
        <MetricDetailsModal
          metric={activeModal}
          onClose={() => setActiveModal(null)}
          onRunQuery={() => {
            const q = activeModal.query;
            setActiveModal(null);
            onSelectQuery?.(q);
          }}
        />
      )}
    </div>
  );
}

// ── Individual Metric Card Component ─────────────────────────────────────── //
function MetricCard({
  metric,
  onOpenDetails,
  onRunQuery,
}: {
  metric: GovernedMetric;
  onOpenDetails: () => void;
  onRunQuery: () => void;
}) {
  const isLive = metric.tags.includes("LIVE");
  const sourceTable = metric.tags.find((t) => t !== "LIVE" && t !== "SF100TCL") ?? "";

  return (
    <div className="gov-metric-card">
      {/* Top Header line with badges */}
      <div className="metric-card-head">
        <div className="metric-title-group">
          <h4 className="metric-name">{metric.name}</h4>
          <span className="metric-code">{metric.code}</span>
        </div>

        <div className="metric-badges">
          {metric.status === "PASS" && <span className="badge-pass">● PASS</span>}
          {metric.status === "WARN" && <span className="badge-warn">● WARN</span>}
          {metric.status === "FAIL" && <span className="badge-fail">● FAIL</span>}
          {isLive && <span className="badge-live">⚡ LIVE</span>}
        </div>
      </div>

      {/* Source table reference */}
      {sourceTable && (
        <div className="metric-source-ref">
          <Database size={11} />
          <code>{sourceTable}</code>
          {metric.targetStatus && (
            <span className="metric-target-status">{metric.targetStatus}</span>
          )}
        </div>
      )}

      {/* Main Metric Value & Target */}
      <div className="metric-value-row">
        <span className="metric-big-num">{metric.value}</span>
        {metric.target && <span className="metric-target">{metric.target}</span>}
      </div>

      {/* Forward Outlook Banner */}
      <div className="forward-outlook-bar">
        <div className="outlook-content">
          <span className="outlook-dot">●</span>
          <span className="outlook-label">CHANNEL INSIGHT</span>
          <span className="outlook-text">{metric.forwardOutlook}</span>
        </div>
        <button className="details-link" onClick={onOpenDetails}>
          Details &rsaquo;
        </button>
      </div>

      {/* PoP / YoY Comparison stats */}
      <div className="comparison-row">
        <span className="comp-item">{metric.pop}</span>
        <span className="comp-item">{metric.yoy}</span>
      </div>

      {/* Sparkline Chart */}
      <div className="sparkline-container">
        <SparklineSvg data={metric.sparkline} targetValue={metric.targetValue} metricId={metric.id} />
        <div className="sparkline-axis">
          <span>Jan 2001</span>
          <span className="axis-target">{metric.targetLabel || "12 months"}</span>
          <span>Dec 2001</span>
        </div>
      </div>

      {/* Description */}
      <p className="metric-description">{metric.description}</p>

      {/* Footer Tags & Drilldown action */}
      <div className="metric-card-footer">
        <div className="metric-tags">
          {metric.tags.map((tag) => (
            <span
              key={tag}
              className={`tag-pill ${tag === "LIVE" ? "tag-live" : tag === "SF100TCL" ? "tag-source" : ""}`}
            >
              {tag}
            </span>
          ))}
        </div>
        <button className="rows-behind-link" onClick={onRunQuery}>
          Query in AI Chat &rsaquo;
        </button>
      </div>
    </div>
  );
}

// ── Custom Vector Sparkline Component ────────────────────────────────────── //
function SparklineSvg({
  data,
  targetValue,
  metricId,
}: {
  data: number[];
  targetValue?: number;
  metricId?: string;
}) {
  const width = 300;
  const height = 55;
  const padding = 6;

  const safeData = data.length > 0 ? data : [0];
  const min = Math.min(...safeData, targetValue ?? Infinity);
  const max = Math.max(...safeData, targetValue ?? -Infinity);
  const range = max - min || 1;

  const points = safeData.map((val, idx) => {
    const x = padding + (idx / Math.max(safeData.length - 1, 1)) * (width - 2 * padding);
    const y = height - padding - ((val - min) / range) * (height - 2 * padding);
    return { x, y };
  });

  const pathD = points.reduce(
    (acc, pt, idx) => (idx === 0 ? `M ${pt.x} ${pt.y}` : `${acc} L ${pt.x} ${pt.y}`),
    ""
  );

  let targetY: number | null = null;
  if (targetValue !== undefined) {
    targetY = height - padding - ((targetValue - min) / range) * (height - 2 * padding);
  }

  const areaD = `${pathD} L ${points[points.length - 1].x} ${height} L ${points[0].x} ${height} Z`;
  const gradId = `sparkGrad-${metricId ?? "default"}`;

  return (
    <svg className="sparkline-svg" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.2" />
          <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.0" />
        </linearGradient>
      </defs>

      {/* Dashed Target line */}
      {targetY !== null && (
        <line
          x1="0"
          y1={targetY}
          x2={width}
          y2={targetY}
          stroke="#64748b"
          strokeWidth="1"
          strokeDasharray="4 3"
        />
      )}

      {/* Fill Gradient Area */}
      <path d={areaD} fill={`url(#${gradId})`} />

      {/* Main Sparkline Stroke */}
      <path d={pathD} fill="none" stroke="#38bdf8" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />

      {/* End Point Dot */}
      {points.length > 0 && (
        <circle
          cx={points[points.length - 1].x}
          cy={points[points.length - 1].y}
          r="3"
          fill="#38bdf8"
        />
      )}
    </svg>
  );
}

// ── Metric Details Modal Component ───────────────────────────────────────── //
function MetricDetailsModal({
  metric,
  onClose,
  onRunQuery,
}: {
  metric: GovernedMetric;
  onClose: () => void;
  onRunQuery: () => void;
}) {
  return (
    <div className="gov-modal-backdrop" onClick={onClose}>
      <div className="gov-modal-card" onClick={(e) => e.stopPropagation()}>
        <header className="gov-modal-header">
          <div>
            <div className="modal-title-row">
              <h3>{metric.name}</h3>
              <span className="metric-code">{metric.code}</span>
            </div>
            <p className="modal-subtitle">Live TPC-DS Metric · SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL</p>
          </div>
          <button className="modal-close-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </header>

        <div className="gov-modal-body">
          <div className="modal-section">
            <h4><ShieldCheck size={14} /> SQL Formula (run against Snowflake)</h4>
            <div className="code-box">
              <code>{metric.sqlFormula}</code>
            </div>
          </div>

          <div className="modal-section">
            <h4><Sparkles size={14} /> Channel Insight</h4>
            <p className="outlook-detail-text">{metric.outlookDetails}</p>
          </div>

          <div className="modal-section">
            <h4><Database size={14} /> Source Table</h4>
            <p className="view-ref-text">
              Database: <code>SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL</code>
              <br />
              Tables: <code>{metric.tags.filter((t) => t !== "LIVE" && t !== "SF100TCL").join(", ")}</code>
              <br />
              Filter: <code>DATE_DIM.D_YEAR = 2001</code>, grouped by <code>D_MOY</code>
            </p>
          </div>
        </div>

        <footer className="gov-modal-footer">
          <button className="modal-secondary-btn" onClick={onClose}>
            Close
          </button>
          <button className="modal-primary-btn" onClick={onRunQuery}>
            <CheckCircle2 size={16} /> Run Query in AI Chat
          </button>
        </footer>
      </div>
    </div>
  );
}
