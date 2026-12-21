import { useCallback, useEffect, useMemo, useState } from "react";
import ApprovalQueue from "./ApprovalQueue";

type AnyRecord = Record<string, any>;
type Snapshot = { id: number; captured_at: string; payload: AnyRecord };
type Dashboard = { exchange?: string; stake_currency?: string; dry_run?: boolean; initial_state?: string; version?: unknown; balance?: AnyRecord; profit?: AnyRecord; open_trades?: unknown; trade_count?: AnyRecord; captured_at?: string };
const record = (v: unknown): AnyRecord => v && typeof v === "object" && !Array.isArray(v) ? v as AnyRecord : {};
const array = (v: unknown): AnyRecord[] => Array.isArray(v) ? v.map(record) : [];
const num = (...vs: unknown[]): number | null => { for (const v of vs) { const n = typeof v === "number" ? v : Number(v); if (Number.isFinite(n)) return n; } return null; };
const money = (v: unknown, c = "EUR") => { const n = num(v); return n === null ? "—" : new Intl.NumberFormat("nl-NL", { style: "currency", currency: c, maximumFractionDigits: 2 }).format(n); };
const pct = (v: unknown) => { const n = num(v); return n === null ? "—" : `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`; };
const date = (v?: string) => v ? new Date(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "Nog geen update";
const navItems = [{ id: "overview", icon: "⌂", label: "Overview" }, { id: "performance", icon: "⌁", label: "Performance" }, { id: "positions", icon: "⇄", label: "Trades" }, { id: "account", icon: "▤", label: "Portfolio & ledger" }, { id: "system", icon: "⚙", label: "Settings" }, { id: "approvals", icon: "✓", label: "Approvals" }];
function Metric({ icon, label, value, note, accent = "" }: { icon: string; label: string; value: string; note: string; accent?: string }) {
  return <article className="metric-card"><div className={`metric-icon ${accent}`}>{icon}</div><div className="metric-copy"><span className="eyebrow">{label}</span><strong>{value}</strong><small>{note}</small></div><div className="sparkline" aria-hidden="true"><i/><i/><i/><i/><i/><i/><i/></div></article>;
}
function ProfitChart({ snapshots, currency }: { snapshots: Snapshot[]; currency: string }) {
  const values = snapshots.map(s => { const p = record(s.payload.profit); return num(p.profit_all_fiat, p.profit_closed_fiat); }).filter((v): v is number => v !== null);
  if (values.length < 2) return <div className="chart-empty"><span>⌁</span><strong>Performance history will appear here</strong><small>At least two successful dashboard snapshots are needed to draw a trend.</small></div>;
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const points = values.map((v, i) => `${(i / (values.length - 1)) * 100},${92 - ((v - min) / span) * 78}`).join(" ");
  return <div className="chart-area"><div className="chart-y"><span>{money(max, currency)}</span><span>{money((max + min) / 2, currency)}</span><span>{money(min, currency)}</span></div><svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Profit history chart"><defs><linearGradient id="area" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#16b8ff" stopOpacity=".32"/><stop offset="100%" stopColor="#16b8ff" stopOpacity="0"/></linearGradient></defs><path d={`M ${points.split(" ").join(" L ")} L 100 100 L 0 100 Z`} fill="url(#area)"/><polyline points={points} className="chart-line"/></svg><div className="chart-x"><span>Oldest snapshot</span><span>Latest snapshot</span></div></div>;
}
export default function App() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [lastUpdated, setLastUpdated] = useState("");
  const [active, setActive] = useState("overview");
  const load = useCallback(async () => {
    try {
      const [d, h] = await Promise.all([fetch("/api/dashboard", { cache: "no-store" }), fetch("/api/snapshots?limit=48", { cache: "no-store" })]);
      if (!d.ok) { const body = await d.json().catch(() => ({})); throw new Error(body.detail || "Dashboard API unavailable"); }
      if (!h.ok) throw new Error("Could not load snapshot history");
      const dashboard = await d.json();
      if (dashboard.dry_run !== true) throw new Error("Safety check blocked the dashboard: dry-run mode is not confirmed.");
      setData(dashboard); setSnapshots(await h.json()); setLastUpdated(new Date().toISOString()); setError("");
    } catch (e) { setError(e instanceof Error ? e.message : "Unexpected dashboard error"); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); const timer = window.setInterval(() => void load(), 15000); return () => window.clearInterval(timer); }, [load]);
  const currency = data?.stake_currency || "EUR";
  const balance = record(data?.balance), profit = record(data?.profit), count = record(data?.trade_count);
  const positions = array(data?.open_trades);
  const total = num(balance.total, balance.stake, balance.free);
  const available = num(balance.free, balance.total, balance.stake);
  const profitValue = num(profit.profit_all_fiat, profit.profit_closed_fiat);
  const version = useMemo(() => { const v = record(data?.version); return String(v.version || data?.version || "—"); }, [data?.version]);
  const scrollTo = (id: string) => { setActive(id); document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }); };
  return <main className="app-shell">
    <aside className="sidebar"><div className="side-brand"><div className="brand-star">✦</div><div><b>OISTARS</b><small>TRADING DASHBOARD</small></div></div><div className="side-label">WORKSPACE</div><nav>{navItems.map(n => <button key={n.id} className={active === n.id ? "nav-link selected" : "nav-link"} onClick={() => scrollTo(n.id)}><span>{n.icon}</span>{n.label}</button>)}</nav><div className="sidebar-bottom"><div className="orb">✦</div><b>OISTARS</b><small>Intelligent trading.<br/>Responsible by design.</small></div></aside>
    <div className="main-column">
      <header className="topbar"><div className="mobile-brand"><span className="brand-star">✦</span><b>OISTARS</b></div><div className="exchange-title"><span className="kraken-mark">◉</span><b>kraken</b><span className="top-divider"/><span>EUR</span><span className="green-dot"/><span className="muted">Dry-run environment</span></div><div className="top-right"><span className="simulation-pill">⬟ Simulation only</span><span className="connection"><i/> {error ? "Disconnected" : loading ? "Connecting" : "API reachable"}</span></div></header>
      {error && <div className="notice error"><b>Connection issue</b><span>{error} · Retrying automatically.</span><button onClick={() => { setLoading(true); void load(); }}>Retry</button></div>}
      {!error && loading && <div className="notice">Connecting to the read-only Freqtrade API…</div>}
      <section id="overview" className="page-section"><div className="page-heading"><div><span className="eyebrow">KRAKEN SPOT · ACCOUNT OVERVIEW</span><h1>Good trading starts with clarity.</h1><p>Your portfolio and bot telemetry, in one place.</p></div><button className="refresh-button" onClick={() => { setLoading(true); void load(); }}>↻ <span>Refresh</span></button></div>
        <div className="metric-grid"><Metric icon="€" label="Simulated balance" value={money(total, currency)} note={`Available ${money(available, currency)}`} accent="blue"/><Metric icon="↗" label="Total profit / loss" value={money(profitValue, currency)} note={pct(profit.profit_all_percent ?? profit.profit_closed_percent)} accent="green"/><Metric icon="⇄" label="Open trades" value={String(positions.length)} note={`Trade capacity ${num(count.total, count.current, count.open) ?? "—"}`} accent="violet"/><Metric icon="◉" label="Bot status" value={data?.initial_state || "Stopped"} note="Dry-run only" accent="green"/></div>
      </section>
      <section className="primary-grid">
        <article className="panel chart-panel" id="performance"><div className="panel-heading"><div><span className="eyebrow">ACCOUNT HISTORY</span><h2>Performance</h2></div><span className="panel-tag">EUR · SNAPSHOTS</span></div><ProfitChart snapshots={snapshots} currency={currency}/></article>
        <article className="panel exchange-panel" id="system"><div className="panel-heading"><div><span className="eyebrow">EXCHANGE CONNECTION</span><h2>Kraken</h2></div><span className="exchange-logo">◉</span></div><div className="detail-row"><span>Market</span><b>Spot</b></div><div className="detail-row"><span>Stake currency</span><b>{currency}</b></div><div className="detail-row"><span>Execution</span><b className="safe">Simulation only</b></div><div className="detail-row"><span>Bot state</span><b>{data?.initial_state || "stopped"}</b></div><div className="detail-row"><span>Freqtrade version</span><b>{version}</b></div></article>
      </section>
      <section className="panel positions-panel" id="positions"><div className="panel-heading"><div><span className="eyebrow">MARKET ACTIVITY</span><h2>Open positions</h2></div><span className="panel-tag">{positions.length} OPEN</span></div>{positions.length === 0 ? <div className="empty-positions"><span className="empty-symbol">◎</span><b>No open positions</b><small>Simulated positions reported by Freqtrade will appear here.</small></div> : <div className="table-scroll"><table><thead><tr><th>Trading pair</th><th>Side</th><th>Amount</th><th>Open rate</th><th>Profit</th></tr></thead><tbody>{positions.map((p, i) => <tr key={p.trade_id ?? i}><td>{String(p.pair || "—")}</td><td>{p.is_short ? "Short" : "Long"}</td><td>{num(p.amount)?.toFixed(6) ?? "—"}</td><td>{money(p.open_rate, currency)}</td><td>{pct(p.profit_pct)}</td></tr>)}</tbody></table></div>}</section>
      <section className="panel ledger-panel" id="account"><div className="panel-heading"><div><span className="eyebrow">ACCOUNT & DATA</span><h2>Portfolio and ledger</h2></div><span className="panel-tag">READ-ONLY</span></div><div className="ledger-grid"><div><small>Reporting currency</small><b>{currency}</b></div><div><small>Snapshot records</small><b>{snapshots.length}</b></div><div><small>Database</small><b>PostgreSQL</b></div><div><small>Last refresh</small><b>{date(lastUpdated)}</b></div></div><p className="ledger-note">This view reports Freqtrade telemetry and dashboard snapshots. It does not initiate transfers, withdrawals, payouts or SEPA payments.</p></section>
      <ApprovalQueue />
      <footer><span><i className="green-dot"/> Protected environment · Read-only controls</span><span>Last update: {date(lastUpdated)}</span></footer>
    </div>
    <nav className="mobile-nav" aria-label="Mobile navigation">{navItems.map(n => <button key={n.id} className={active === n.id ? "mobile-active" : ""} onClick={() => scrollTo(n.id)}><span>{n.icon}</span><small>{n.label === "Portfolio & ledger" ? "Portfolio" : n.label}</small></button>)}</nav>
  </main>;
}
