import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import PageHelp from "../components/PageHelp";
import { formatUnits } from "../usage";
import { navigate, planState, safePaymentUrl } from "../billing";

export default function BillingPage() {
  const { current, can } = useWorkspace(); const wsId = current.id;
  const allowed = can("workspace:update"), owner = can("billing:manage");
  const [v, setV] = useState(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const back = typeof window !== "undefined" && /checkout=done/.test(window.location.search);
  const load = useCallback(() => api.billing(wsId).then((x) => { setV(x); setErr(""); }).catch((e) => setErr(e.message)), [wsId]);
  useEffect(() => { if (allowed) { setV(null); load(); } }, [allowed, load]);

  if (!allowed) return (<><h1>Billing</h1><div className="card"><p className="hint">Billing is available to workspace admins and owners.</p></div></>);

  async function go(call) {
    setBusy(true); setErr("");
    try { const { url } = await call(wsId); const safe = safePaymentUrl(url); if (!safe) throw new Error("The payment provider gave an unexpected answer. Please try again."); navigate(safe); }
    catch (e) { setErr(e.message); setBusy(false); }
  }
  const st = planState(v);

  return (
    <>
      <h1>Billing</h1><PageHelp id="billing" />
      {err && <div className="msg err" role="alert">{err}</div>}
      {back && <div className="msg ok" role="status">Thank you. Your plan updates as soon as the payment is confirmed, which usually takes a few seconds. <button className="btn-s" type="button" onClick={load}>Refresh</button></div>}
      {!v && !err && <p className="hint">Loading…</p>}
      {v && st && (<div className="card">
        <div className="acts" data-testid="plan-status"><span className={`pill ${st.tone}`}>{st.label}</span><span className="hint" style={{ margin: 0 }}>{st.detail}</span></div>
        {v.enabled && <p data-testid="ai-allowance">Monthly AI allowance: <strong>{v.monthly_ai_cap_units ? `${formatUnits(v.monthly_ai_cap_units)} tokens` : "no cap"}</strong>.</p>}
        {v.enabled && owner && (<div className="acts">
          {!st.paid && <button className="btn" type="button" disabled={busy} onClick={() => go(api.billingCheckout)}>Upgrade</button>}
          {v.status && <button className="btn-s" type="button" disabled={busy} onClick={() => go(api.billingPortal)}>Manage billing</button>}
        </div>)}
        {v.enabled && !owner && <p className="hint">Only the workspace owner can change the plan or the payment method.</p>}
        {v.enabled && <p className="hint">Payments are handled by Polar. Card details never reach this service. A paid workspace must be cancelled here before it can be deleted.</p>}
      </div>)}
    </>
  );
}
