import { useEffect, useState } from "react";

type Dashboard = { exchange?: string; stake_currency?: string; dry_run?: boolean; balance?: unknown; profit?: unknown; open_trades?: unknown; trade_count?: unknown; version?: unknown };
export default function App() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const load = () => fetch("/api/dashboard").then(r => { if (!r.ok) throw new Error("Backend unavailable or bot not confirmed in dry-run"); return r.json(); }).then(setData).catch(e => setError(String(e)));
    load(); const timer = window.setInterval(load, 15000); return () => window.clearInterval(timer);
  }, []);
  return <main>
    <header><div><small>OISTARS · FREQTRADE</small><h1>Trading control room</h1><p>Kraken spot · EUR reporting · simulated environment</p></div><span className="pill">DRY-RUN ONLY</span></header>
    {error && <p className="error">{error}</p>}
    <section className="grid">
      <article><label>Exchange</label><strong>{data?.exchange ?? "Kraken"}</strong></article>
      <article><label>Stake currency</label><strong>{data?.stake_currency ?? "EUR"}</strong></article>
      <article><label>Execution mode</label><strong>{data?.dry_run === true ? "Simulation" : "Awaiting confirmation"}</strong></article>
      <article><label>Bot version</label><strong>{JSON.stringify(data?.version ?? "—")}</strong></article>
    </section>
    <section className="panel"><h2>Read-only account telemetry</h2><p>Balances, profit, open trades and trade count are fetched from Freqtrade's authenticated read-only endpoints.</p>
      <pre>{JSON.stringify({balance:data?.balance ?? "—", profit:data?.profit ?? "—", open_trades:data?.open_trades ?? "—", trade_count:data?.trade_count ?? "—"}, null, 2)}</pre>
    </section>
    <footer>Bot remains stopped by default. This dashboard does not submit orders, withdrawals or transfers.</footer>
  </main>;
}
