import { useState, useEffect, FormEvent } from "react";
import { ArrowUp, LoaderCircle, BarChart3, Package, Store, Tag, Users, Sparkles } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, LineChart, Line } from "recharts";
import { formatValue } from "./App";
import type { ChatResponse } from "./App";

type DashboardKpiResponse = {
  total_items: number;
  total_stores: number;
  total_promotions: number;
  active_customers: number;
};

const API_BASE = import.meta.env.VITE_API_URL || "";

export default function Dashboard({ sessionId, fastMode }: { sessionId: string, fastMode: boolean }) {
  const [kpis, setKpis] = useState<DashboardKpiResponse | null>(null);
  const [loadingKpis, setLoadingKpis] = useState(true);
  
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [chartData, setChartData] = useState<{
    data: any[];
    xAxis: string;
    yAxis: string;
    type: "bar" | "line";
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoadingKpis(true);
    fetch(`${API_BASE}/api/dashboard/kpi`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data) setKpis(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoadingKpis(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!question.trim() || busy) return;
    const asked = question;
    setBusy(true); setError("");
    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: asked, session_id: sessionId, execute: true, fast_mode: fastMode }),
      });
      const payload: ChatResponse = await response.json();
      if (!response.ok) throw new Error((payload as any).detail ?? "The request failed.");
      
      if (payload.status === "failed" || payload.status === "approval_required") {
        setError(payload.insight + (payload.validation?.errors?.length ? " " + payload.validation.errors.join(", ") : ""));
        setChartData(null);
        return;
      }

      const result = payload.result;
      if (result && result.columns.length >= 2 && result.rows.length > 0) {
        let yCol = result.columns.find((c) => {
          const lower = c.toLowerCase();
          return lower.includes("total") || lower.includes("sum") || lower.includes("revenue") || lower.includes("profit") || lower.includes("amount") || lower.includes("count") || lower.includes("units");
        });
        
        let xCol = result.columns.find((c) => {
          if (c === yCol) return false;
          const lower = c.toLowerCase();
          return lower.includes("date") || lower.includes("month") || lower.includes("year") || 
                 lower.includes("name") || lower.includes("category") || lower.includes("reason") || lower.includes("state") || lower.includes("store");
        });

        if (!yCol && !xCol) {
            xCol = result.columns[0];
            yCol = result.columns[1];
        } else if (!yCol) {
            yCol = result.columns.find((c) => c !== xCol) || result.columns[1];
        } else if (!xCol) {
            xCol = result.columns.find((c) => c !== yCol) || result.columns[0];
        }
        
        const formattedData = result.rows.map(row => ({
          ...row,
          [yCol]: Number(row[yCol]) || 0
        }));

        setChartData({
          data: formattedData,
          xAxis: xCol as string,
          yAxis: yCol as string,
          type: result.rows.length > 15 || (xCol as string).toLowerCase().includes("date") ? "line" : "bar"
        });
      } else {
        setError("Could not generate a chart from the result. Try asking for a metric grouped by a dimension (e.g. 'Revenue by month').");
        setChartData(null);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The request failed.");
      setChartData(null);
    } finally { 
      setBusy(false); 
    }
  }

  return (
    <div className="dashboard-view">
      <header className="dash-header">
        <div className="dash-header-content">
          <span className="eyebrow">LIVE METRICS</span>
          <h2>Enterprise Overview</h2>
        </div>
      </header>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-icon-wrap"><Package size={24} /></div>
          <div className="kpi-info">
            <span className="kpi-value">
              {loadingKpis ? <LoaderCircle className="spin" size={24} /> : formatValue(kpis?.total_items)}
            </span>
            <span className="kpi-label">Total Products</span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon-wrap"><Store size={24} /></div>
          <div className="kpi-info">
            <span className="kpi-value">
              {loadingKpis ? <LoaderCircle className="spin" size={24} /> : formatValue(kpis?.total_stores)}
            </span>
            <span className="kpi-label">Retail Locations</span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon-wrap"><Tag size={24} /></div>
          <div className="kpi-info">
            <span className="kpi-value">
              {loadingKpis ? <LoaderCircle className="spin" size={24} /> : formatValue(kpis?.total_promotions)}
            </span>
            <span className="kpi-label">Active Promotions</span>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon-wrap"><Users size={24} /></div>
          <div className="kpi-info">
            <span className="kpi-value">
              {loadingKpis ? <LoaderCircle className="spin" size={24} /> : formatValue(kpis?.active_customers)}
            </span>
            <span className="kpi-label">Total Customers</span>
          </div>
        </div>
      </div>

      <section className="chart-builder">
        <header className="builder-header">
          <div>
            <h3><Sparkles size={16} /> Deep Insights Generator</h3>
            <p>Generate heavy analytical charts on-demand using natural language.</p>
          </div>
          <form className="builder-form" onSubmit={submit}>
            <div className="input-wrap">
              <input 
                value={question} 
                onChange={(event) => setQuestion(event.target.value)} 
                placeholder="e.g. Revenue by month in 2001..." 
                disabled={busy}
              />
              <button className="generate-btn" type="submit" disabled={busy || !question.trim()}>
                {busy ? <LoaderCircle className="spin" size={16} /> : <ArrowUp size={16} />}
                <span>{busy ? (fastMode ? "Analyzing 10GB..." : "Analyzing 100GB...") : "Generate"}</span>
              </button>
            </div>
          </form>
        </header>
        
        <div className="chart-display">
          {error && <div className="chart-error">{error}</div>}
          
          {chartData ? (
            <div className="recharts-wrapper">
              <h4>{question}</h4>
              <ResponsiveContainer width="100%" height={350}>
                {chartData.type === "bar" ? (
                  <BarChart data={chartData.data} margin={{ top: 20, right: 30, left: 20, bottom: 50 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(255,255,255,0.05)" />
                    <XAxis dataKey={chartData.xAxis} tickFormatter={(val) => formatValue(val)} tick={{fill: '#888', fontSize: 12}} tickMargin={12} angle={chartData.data.length > 5 ? -45 : 0} textAnchor={chartData.data.length > 5 ? "end" : "middle"} stroke="rgba(255,255,255,0.1)" />
                    <YAxis tickFormatter={(val) => formatValue(val)} tick={{fill: '#888', fontSize: 12}} stroke="rgba(255,255,255,0.1)" />
                    <Tooltip 
                      formatter={(value: any) => formatValue(value)}
                      contentStyle={{ backgroundColor: 'rgba(20,20,20,0.9)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '8px', backdropFilter: 'blur(10px)' }}
                    />
                    <Bar dataKey={chartData.yAxis} fill="url(#colorGradient)" radius={[6, 6, 0, 0]} />
                    <defs>
                      <linearGradient id="colorGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#4ade80" stopOpacity={1}/>
                        <stop offset="95%" stopColor="#3b82f6" stopOpacity={1}/>
                      </linearGradient>
                    </defs>
                  </BarChart>
                ) : (
                  <LineChart data={chartData.data} margin={{ top: 20, right: 30, left: 20, bottom: 50 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(255,255,255,0.05)" />
                    <XAxis dataKey={chartData.xAxis} tickFormatter={(val) => formatValue(val)} tick={{fill: '#888', fontSize: 12}} tickMargin={12} stroke="rgba(255,255,255,0.1)" />
                    <YAxis tickFormatter={(val) => formatValue(val)} tick={{fill: '#888', fontSize: 12}} stroke="rgba(255,255,255,0.1)" />
                    <Tooltip 
                      formatter={(value: any) => formatValue(value)}
                      contentStyle={{ backgroundColor: 'rgba(20,20,20,0.9)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '8px', backdropFilter: 'blur(10px)' }}
                    />
                    <Line type="monotone" dataKey={chartData.yAxis} stroke="#4ade80" strokeWidth={3} dot={{r: 4, fill: '#3b82f6', strokeWidth: 0}} activeDot={{r: 6, fill: '#4ade80'}} />
                  </LineChart>
                )}
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="chart-empty">
              <div className="empty-icon-ring"><BarChart3 size={32} /></div>
              <p>Ready to analyze multi-channel data.</p>
              <div className="chart-suggestions">
                <button onClick={() => setQuestion("Show me total store revenue by month in 2001")}>Revenue by month</button>
                <button onClick={() => setQuestion("Top 10 product categories by total store revenue")}>Top 10 categories</button>
                <button onClick={() => setQuestion("Top 5 stores by total units sold")}>Top 5 stores</button>
                <button onClick={() => setQuestion("Total net profit grouped by state")}>Profit by state</button>
                <button onClick={() => setQuestion("Compare total revenue by item brand")}>Revenue by brand</button>
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
