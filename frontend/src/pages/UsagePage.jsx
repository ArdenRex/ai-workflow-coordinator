import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import PageHelp from "../components/PageHelp";
import { dayBars, dayText, formatUnits, monthLabel, parseCap, usageState } from "../usage";

const Tile = ({ label, value, hint }) => (<div className="card" style={{ flex: "1 1 150px", marginBottom: 0 }}><div className="hint">{label}</div>
  <div style={{ fontSize: 26, fontWeight: 700, color: "var(--text)" }} data-testid={`tile-${label}`}>{value}</div>{hint && <div className="hint" style={{ margin: 0 }}>{hint}</div>}</div>);

export default function UsagePage() {
  const { current, can } = useWorkspace(); const wsId = current.id;
  const allowed = can("audit:read"), canSet = can("policy:update");
  const [v, setV] = useState(null); const [err, setErr] = useState(""); const [ok, setOk] = useState(""); const [busy, setBusy] = useState(false); const [text, setText] = useState("");
  const load = useCallback(() => api.aiUsage(wsId).then((x) => { setV(x); setText(x.workspace_cap_units ? String(x.workspace_cap_units) : ""); setErr(""); }).catch((e) => setErr(e.message)), [wsId]);
  useEffect(() => { if (allowed) { setV(null); load(); } }, [allowed, load]);

  if (!allowed) return (<><h1>AI usage</h1><div className="card"><p className="hint">AI usage is available to workspace admins and owners. Ask an admin how much of the monthly allowance is used.</p></div></>);

  async function save(value) {
    setBusy(true); setErr(""); setOk("");
    try { const x = await api.setAiLimit(wsId, value); setV(x); setText(x.workspace_cap_units ? String(x.workspace_cap_units) : ""); setOk(value === null ? "Limit removed." : "Limit saved."); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  }
  const submit = (e) => { e.preventDefault(); const p = parseCap(text); if (p.error) { setErr(p.error); setOk(""); } else save(p.value); };
  const st = usageState(v);
  const bars = v ? dayBars(v.days) : [];

  return (
    <>
      <h1>AI usage</h1><PageHelp id="usage" />
      {err && <div className="msg err" role="alert">{err}</div>}
      {ok && <div className="msg ok" role="status">{ok}</div>}
      {!v && !err && <p className="hint">Loading…</p>}
      {v && (<>
        {st && <div className="acts" style={{ margin: "10px 0" }} data-testid="usage-status"><span className={`pill ${st.tone}`}>{st.label}</span><span className="hint" style={{ margin: 0 }}>{st.detail}</span></div>}
        <h2>{monthLabel(v.month)}</h2>
        <div className="acts" style={{ alignItems: "stretch", gap: 12, flexWrap: "wrap" }}>
          <Tile label="Used" value={formatUnits(v.total_units)} hint="tokens this month" />
          <Tile label="Requests" value={v.calls.toLocaleString("en-US")} hint={v.failed_calls > 0 ? `${v.failed_calls} failed` : "none failed"} />
          <Tile label="Last month" value={formatUnits(v.last_month_units)} hint="tokens" />
        </div>
        {v.percent !== null && (<div className="card" style={{ marginTop: 12 }}><div className="hint">Share of the monthly allowance used</div>
          <div role="progressbar" aria-valuenow={v.percent} aria-valuemin={0} aria-valuemax={100} aria-label="Monthly allowance used" style={{ height: 10, borderRadius: 6, background: "var(--border)", overflow: "hidden", marginTop: 6 }}>
            <div style={{ width: `${v.percent}%`, height: "100%", background: v.status === "blocked" ? "var(--err-text)" : "var(--accent, #e8a33d)" }} /></div></div>)}
        <div className="card">
          <h2>Limits</h2>
          <p className="hint" style={{ marginTop: 0 }}>{v.source === "workspace" ? "This workspace uses its own AI key, so the plan's allowance does not apply to it." : "This workspace uses the platform's AI."} Usage is counted in tokens (small pieces of text sent to and from the AI), not in money. Counts reset on {dayText(v.resets_on)} (UTC).</p>
          <p data-testid="plan-cap">{v.platform_cap_units ? <>Plan allowance: <strong>{formatUnits(v.platform_cap_units)}</strong> tokens a month{v.source === "workspace" ? " (not applied here)" : ""}.</> : "Plan allowance: no cap."}</p>
          {canSet ? (<form onSubmit={submit}>
            <label className="f" htmlFor="u-cap">Your own monthly limit (tokens)</label>
            <input id="u-cap" className="auth-input" inputMode="numeric" autoComplete="off" placeholder="No limit" value={text} onChange={(e) => setText(e.target.value)} />
            <p className="hint">Type a number such as 50000, 50k or 2m. Leave it empty for no limit of your own. The AI pauses for everyone in this workspace once it is reached, and a request already running may go slightly over.</p>
            <div className="acts"><button className="btn-s" type="submit" disabled={busy}>Save limit</button>{v.workspace_cap_units !== null && <button className="btn-s" type="button" disabled={busy} onClick={() => save(null)}>Remove limit</button>}</div>
          </form>) : <p data-testid="own-cap">{v.workspace_cap_units ? <>Your workspace limit: <strong>{formatUnits(v.workspace_cap_units)}</strong> tokens a month.</> : "No workspace limit set."}</p>}
        </div>
        <div className="card"><h2>Day by day</h2>
          {bars.length === 0 ? <p className="hint">No AI requests yet this month.</p> : (
            <table className="t"><thead><tr><th>Day</th><th>Tokens</th><th>Requests</th><th aria-hidden="true" /></tr></thead>
              <tbody>{bars.map((d) => (<tr key={d.day} data-testid="usage-day"><td>{dayText(d.day)}</td><td>{formatUnits(d.units)}</td><td>{d.calls}</td>
                <td style={{ width: "40%" }}><div style={{ width: `${d.width}%`, height: 8, borderRadius: 4, background: "var(--accent, #e8a33d)" }} aria-hidden="true" /></td></tr>))}</tbody></table>)}
        </div>
      </>)}
    </>
  );
}
