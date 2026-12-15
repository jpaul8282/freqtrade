import { useCallback, useEffect, useMemo, useState } from "react";

type AnyRecord = Record<string, any>;
type Snapshot = { id: number; captured_at: string; payload: AnyRecord };
type Dashboard = {
  exchange?: string;
  stake_currency?: string;
  dry_run?: boolean;
  initial_state?: string;
  version?: unknown;
  balance?: AnyRecord;
  profit?: AnyRecord;
  open_trades?: unknown;
  trade_count?: AnyRecord;
  captured_at?: string;
};

const record = (value: unknown): AnyRecord =>
  value && typeof value === "object" && !Array.isArray(value) ? value as AnyRecord : {};
const array = (value: unknown): AnyRecord[] => Array.isArray(value) ? value.map(record) : [];
const number = (...values: unknown[]): number | null => {
  for (const value of values) {
    const parsed = typeof value === "number" ? value : Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
};
const money = (value: unknown, currency = "EUR") => {
  const n = number(value);
  return n === null ? "—" : new Intl.NumberFormat("en-IE", {
    style: "currency", currency, maximumFractionDigits: 2,
  }).format(n);
};
const percent = (value: unknown) => {
  const n = number(value);
  return n === null ? "—" : `${n.toFixed(2)}%`;
};
const shortDate = (value?: string) => value
  ? new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })
  : "Waiting for first update";

function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return <article className="metric"><span className="eyebrow">{label}</span><strong>{value}</strong>{hint && <small>{hint}</small>}</article>;
}

function HistoryChart({ snapshots, currency }: { snapshots: Snapshot[]; currency: string }) {
  const points = snapshots.map(s => {
    const p = record(s.payload.profit);
    return number(p.profit_all_coin, p.profit_closed_coin, p.profit_all_fiat, p.profit_closed_fiat);
  }).filter((n): n is number => n !== null);
  if (points.length < 2) return <div className="empty-chart">Historical performance will appear after at least two dashboard refreshes.</div>;
  const min = Math.min(...points), max = Math.max(...points), span = max - min || 1;
  const coords = points.map((p, i) => `${(i / (points.length - 1)) * 100},${92 - ((p - min) / span) * 78}`).join(" ");
  return <div className="chart-wrap">
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Profit history trend">
      <line x1="0" y1="92" x2="100" y2="92" className="chart-axis" />
      <polyline points={coords} className="chart-line" />
    </svg>
    <div className="chart-labels"><span>Oldest</span><span>Latest</span></div>
    <small>Latest recorded profit: {money(points[points.length - 1], currency)} · {points.length} samples</small>
  </div>;
}

export default function App() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [lastUpdated, setLastUpdated] = useState("");

  const load = useCallback(async () => {
    try {
      const [dashboardResponse, historyResponse] = await Promise.all([
        fetch("/api/dashboard", { cache: "no-store" }),
        fetch("/api/snapshots?limit=48", { cache: "no-store" }),
      ]);
      if (!dashboardResponse.ok) {
        const body = await dashboardResponse.json().catch(() => ({}));
        throw new Error(body.detail || "Dashboard API unavailable");
      }
      if (!historyResponse.ok) throw new Error("Could not load snapshot history");
      const dashboard = await dashboardResponse.json();
      const history = await historyResponse.json();
      if (dashboard.dry_run !== true) throw new Error("Safety check failed: bot is not confirmed in dry-run mode");
      setData(dashboard);
      setSnapshots(Array.isArray(history) ? history : []);
      setLastUpdated(new Date().toISOString());
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unexpected dashboard error");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 15000);
    return () => window.clearInterval(timer);
  }, [load]);

  const currency = data?.stake_currency || "EUR";
  const profit = record(data?.profit);
  const balance = record(data?.balance);
  const openTrades = array(data?.open_trades);
  const count = record(data?.trade_count);
  const totalProfit = number(profit.profit_all_fiat, profit.profit_closed_fiat, profit.profit_all_coin, profit.profit_closed_coin);
  const available = number(balance.free, balance.total, balance.stake);
  const total = number(balance.total, balance.stake, balance.free);
  const tradeCount = number(count.total, count.current, count.open, openTrades.length);
  const botVersion = useMemo(() => {
    const v = record(data?.version);
    return String(v.version || data?.version || "—");
  }, [data?.version]);

  return <main className="shell">
    <header className="topbar">
      <div className="brand"><div className="brand-mark">O</div><div><span className="eyebrow">OISTARS · FREQTRADE</span><h1>Trading overview</h1><p>Kraken spot <i /> EUR account <i /> simulated environment</p></div></div>
      <div className="status-stack"><span className="status-pill"><b /> DRY-RUN ONLY</span><span className="muted">Bot state: {data?.initial_state || "stopped"}</span></div>
    </header>

    {error && <div className="notice error"><strong>Connection issue</strong><span>{error}. The dashboard will retry automatically.</span></div>}
    {!error && loading && <div className="notice">Connecting to the read-only Freqtrade API…</div>}

    <section className="section-head"><div><span className="eyebrow">ACCOUNT SNAPSHOT</span><h2>At a glance</h2></div><div className="refresh-meta"><span className="live-dot" /> Auto-refresh · 15 sec <button onClick={() => { setLoading(true); void load(); }}>Refresh now</button></div></section>
    <section className="metrics">
      <Metric label="Total balance" value={money(total, currency)} hint={`Available: ${money(available, currency)}`} />
      <Metric label="Total profit" value={totalProfit === null ? "—" : money(totalProfit, currency)} hint={percent(profit.profit_all_percent ?? profit.profit_closed_percent)} />
      <Metric label="Open trades" value={String(openTrades.length)} hint={`Trade capacity: ${tradeCount ?? "—"}`} />
      <Metric label="Exchange" value={data?.exchange || "Kraken"} hint={`Freqtrade ${botVersion}`} />
    </section>

    <section className="content-grid">
      <article className="panel performance"><div className="panel-head"><div><span className="eyebrow">ACCOUNT HISTORY</span><h2>Profit trend</h2></div><span className="tag">Snapshot history</span></div><HistoryChart snapshots={snapshots} currency={currency} /></article>
      <article className="panel safety"><span className="eyebrow">SYSTEM SAFETY</span><h2>Protected mode</h2><div className="safety-row"><span>Exchange</span><strong>{data?.exchange || "Kraken"}</strong></div><div className="safety-row"><span>Stake currency</span><strong>{currency}</strong></div><div className="safety-row"><span>Execution</span><strong className="safe-text">Simulation only</strong></div><div className="safety-row"><span>Bot startup</span><strong>{data?.initial_state || "stopped"}</strong></div><div className="safety-foot">No order placement, force-entry, force-exit, withdrawal, transfer or payout controls are available in this app.</div></article>
    </section>

    <section className="panel trades"><div className="panel-head"><div><span className="eyebrow">MARKET ACTIVITY</span><h2>Open positions</h2></div><span className="tag">{openTrades.length} active</span></div>
      {openTrades.length === 0 ? <div className="empty-state"><div className="empty-icon">◎</div><strong>No open positions</strong><span>When Freqtrade reports simulated open positions, they will appear here.</span></div> :
        <div className="table-scroll"><table><thead><tr><th>Pair</th><th>Direction</th><th>Amount</th><th>Open rate</th><th>Current profit</th></tr></thead><tbody>
          {openTrades.map((trade, i) => <tr key={trade.trade_id ?? i}><td>{String(trade.pair || "—")}</td><td>{String(trade.is_short ? "Short" : "Long")}</td><td>{number(trade.amount)?.toFixed(6) ?? "—"}</td><td>{money(trade.open_rate, currency)}</td><td>{percent(trade.profit_pct)}</td></tr>)}
        </tbody></table></div>}
    </section>

    <footer><span>Read-only dashboard · simulated funds only</span><span>Last refresh: {shortDate(lastUpdated)}</span></footer>
  </main>;
}
