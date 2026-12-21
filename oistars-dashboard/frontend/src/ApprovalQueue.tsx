import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";

type Proposal = {
  id: string; operation_type: string; amount: string; currency: string; asset: string;
  market_pair?: string | null; destination_label?: string | null; network?: string | null;
  memo?: string | null; reason: string; status: string; proposer_id: string;
  approver_id?: string | null; created_at: string; reviewed_at?: string | null;
  review_note?: string | null; executable: false;
};
type Safety = { live_trading_enabled: boolean; live_withdrawals_enabled: boolean; live_transfers_enabled: boolean; proposal_execution_available: boolean };
const fmtDate = (v: string) => new Date(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

export default function ApprovalQueue() {
  const [proposerToken, setProposerToken] = useState("");
  const [approverToken, setApproverToken] = useState("");
  const [items, setItems] = useState<Proposal[]>([]);
  const [safety, setSafety] = useState<Safety | null>(null);
  const [operation, setOperation] = useState("TRADE");
  const [amount, setAmount] = useState("25");
  const [currency, setCurrency] = useState("EUR");
  const [asset, setAsset] = useState("BTC");
  const [pair, setPair] = useState("BTC/EUR");
  const [destination, setDestination] = useState("");
  const [network, setNetwork] = useState("");
  const [memo, setMemo] = useState("");
  const [reason, setReason] = useState("");
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!proposerToken && !approverToken) return;
    setBusy(true);
    try {
      const token = approverToken || proposerToken;
      const [list, safe] = await Promise.all([
        fetch("/api/proposals?limit=100", { headers: { "X-Operator-Token": token }, cache: "no-store" }),
        fetch("/api/safety", { cache: "no-store" }),
      ]);
      if (!list.ok) throw new Error((await list.json()).detail || "Unable to load approval queue");
      if (!safe.ok) throw new Error("Unable to load safety state");
      setItems(await list.json()); setSafety(await safe.json()); setMessage("");
    } catch (e) { setMessage(e instanceof Error ? e.message : "Request failed"); }
    finally { setBusy(false); }
  }, [proposerToken, approverToken]);

  useEffect(() => { void load(); }, [load]);

  async function createProposal(event: FormEvent) {
    event.preventDefault(); setBusy(true); setMessage("");
    try {
      const payload: Record<string, unknown> = {
        operation_type: operation, amount, currency, asset, reason,
        idempotency_key: crypto.randomUUID(),
      };
      if (operation === "TRADE") payload.market_pair = pair.toUpperCase();
      else {
        payload.destination_label = destination;
        if (operation === "WITHDRAWAL") payload.network = network;
        if (memo) payload.memo = memo;
      }
      const response = await fetch("/api/proposals", {
        method: "POST", headers: { "Content-Type": "application/json", "X-Operator-Token": proposerToken },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Proposal could not be created");
      setMessage("Proposal saved as PENDING_APPROVAL. No external action was performed.");
      setReason(""); setDestination(""); setMemo("");
      await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : "Request failed"); }
    finally { setBusy(false); }
  }

  async function review(item: Proposal, decision: "approve" | "reject") {
    setBusy(true); setMessage("");
    try {
      const response = await fetch(`/api/proposals/${item.id}/${decision}`, {
        method: "POST", headers: { "Content-Type": "application/json", "X-Operator-Token": approverToken },
        body: JSON.stringify({ note: reviewNotes[item.id] || "" }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Review could not be saved");
      setMessage(decision === "approve" ? "Approved and recorded as APPROVED_NOT_EXECUTABLE. Nothing was sent or traded." : "Proposal rejected. No external action was performed.");
      await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : "Request failed"); }
    finally { setBusy(false); }
  }

  const pending = items.filter(p => p.status === "PENDING_APPROVAL");
  return <section className="panel approvals-panel" id="approvals">
    <div className="panel-heading"><div><span className="eyebrow">CONTROL ROOM · FOUR-EYES REVIEW</span><h2>Proposal & approval queue</h2></div><span className="panel-tag">{pending.length} PENDING</span></div>
    <div className="approval-safety"><span className="safety-pulse"/> <div><b>Approval records only — no execution service</b><small>Live trading, withdrawals and transfers are hard-disabled. Approval never sends an order or moves funds.</small></div><span className="approval-lock">LOCKED</span></div>
    <div className="approval-credentials">
      <label>Proposal operator token<input type="password" autoComplete="off" value={proposerToken} onChange={e => setProposerToken(e.target.value)} placeholder="Enter proposal token (not stored)" /></label>
      <label>Independent approver token<input type="password" autoComplete="off" value={approverToken} onChange={e => setApproverToken(e.target.value)} placeholder="Enter approval token (not stored)" /></label>
      <button type="button" className="refresh-button" onClick={() => void load()} disabled={busy || (!proposerToken && !approverToken)}>{busy ? "Loading…" : "↻ Refresh queue"}</button>
    </div>
    <div className="approval-columns">
      <form className="proposal-form" onSubmit={createProposal}>
        <h3>Create operation proposal</h3>
        <p>Submitting creates a review record only. Use a separate approver token to review it.</p>
        <label>Operation type<select value={operation} onChange={e => { setOperation(e.target.value); setCurrency(e.target.value === "SEPA_TRANSFER" ? "EUR" : "EUR"); }}><option value="TRADE">Trade proposal</option><option value="WITHDRAWAL">Withdrawal proposal</option><option value="SEPA_TRANSFER">SEPA transfer proposal</option></select></label>
        <div className="approval-form-row"><label>Amount<input required type="number" min="0.00000001" step="0.00000001" value={amount} onChange={e => setAmount(e.target.value)} /></label><label>Currency<input required maxLength={16} value={currency} onChange={e => setCurrency(e.target.value.toUpperCase())} /></label></div>
        <label>Asset<input required maxLength={24} value={asset} onChange={e => setAsset(e.target.value.toUpperCase())} /></label>
        {operation === "TRADE" ? <label>Market pair<input required value={pair} onChange={e => setPair(e.target.value.toUpperCase())} placeholder="BTC/EUR" /></label> : <>
          <label>Recipient / destination label<input required maxLength={160} value={destination} onChange={e => setDestination(e.target.value)} placeholder="Pre-verified beneficiary label only" /></label>
          {operation === "WITHDRAWAL" && <label>Network<input required maxLength={64} value={network} onChange={e => setNetwork(e.target.value)} placeholder="Network identifier" /></label>}
          <label>Reference / memo (optional)<input maxLength={160} value={memo} onChange={e => setMemo(e.target.value)} /></label>
        </>}
        <label>Reason and review context<textarea required minLength={8} maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} placeholder="Explain why this proposal is being submitted." /></label>
        <button className="proposal-submit" type="submit" disabled={busy || !proposerToken || reason.trim().length < 8}>＋ Submit proposal for review</button>
      </form>
      <div className="queue-list">
        <div className="queue-title"><h3>Review queue</h3><span>{items.length} records</span></div>
        {message && <div className="approval-message" role="status">{message}</div>}
        {items.length === 0 ? <div className="queue-empty"><span>▤</span><b>No proposal records loaded</b><small>Enter an operator token and refresh, or submit a proposal.</small></div> : items.map(item => <article className="proposal-card" key={item.id}>
          <div className="proposal-card-top"><span className={`status-pill status-${item.status.toLowerCase()}`}>{item.status.replace(/_/g, " ")}</span><small>{fmtDate(item.created_at)}</small></div>
          <div className="proposal-main"><b>{item.operation_type.replace(/_/g, " ")}</b><strong>{item.amount} {item.currency}</strong></div>
          <div className="proposal-details"><span>Asset: {item.asset}</span>{item.market_pair && <span>Pair: {item.market_pair}</span>}{item.destination_label && <span>Recipient: {item.destination_label}</span>}{item.network && <span>Network: {item.network}</span>}<span>Submitted by: {item.proposer_id}</span>{item.approver_id && <span>Reviewed by: {item.approver_id}</span>}</div>
          <p className="proposal-reason">{item.reason}</p>
          {item.review_note && <p className="review-note">Review note: {item.review_note}</p>}
          {item.status === "PENDING_APPROVAL" && <div className="review-controls"><input aria-label="Review note" value={reviewNotes[item.id] || ""} onChange={e => setReviewNotes(v => ({ ...v, [item.id]: e.target.value }))} placeholder="Optional review note" /><button type="button" onClick={() => void review(item, "approve")} disabled={busy || !approverToken}>Approve record</button><button type="button" className="reject-button" onClick={() => void review(item, "reject")} disabled={busy || !approverToken}>Reject</button></div>}
          {item.status === "APPROVED_NOT_EXECUTABLE" && <div className="non-executable">✓ Approved for record only · NOT EXECUTABLE</div>}
          <small className="proposal-id">ID {item.id}</small>
        </article>)}
      </div>
    </div>
    <p className="approval-footnote">Do not enter bank account numbers, full wallet addresses, private keys, API secrets or other credentials in proposal fields. This queue is not a payment or trading interface.</p>
  </section>;
}
