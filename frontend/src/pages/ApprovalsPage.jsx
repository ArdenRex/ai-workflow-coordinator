import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import { APPROVAL_LABELS, APPROVAL_TONES, detailText, eventLabel, inboxCounts, inputLines, RISK_LABELS, RISK_TONES } from "../approvals";
import { actionTitle, approvalSentence, RISK_HELP } from "../language";
import PageHelp from "../components/PageHelp";
import { useAuth } from "../auth/AuthContext";
import { inSentence, useMemberNames, whoLabel } from "../team";
import { auditFilename, buildAuditCsv, downloadCsv, EXPORT_LIMIT, rangeBody, rangeError } from "../auditExport";

const APPROVED_NOTE = "Approved. The work carries on by itself from the screen where it was requested, as long as the person who asked still has it open.";
const REJECTED_NOTE = "Rejected. The AI will not carry out that action.";
const when = (s) => (s ? new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`).toLocaleString() : "—");

function Item({ a, wsId, onChange, members, meId }) {
  const [open, setOpen] = useState(false); const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const lines = inputLines(a.input);
  async function decide(approve) {
    if (approve && !window.confirm(`Approve this? ${approvalSentence(a.tool_id)} The AI may then carry it out.`)) return;
    setBusy(true); setErr("");
    try { await (approve ? api.approve : api.reject)(wsId, a.id, reason.trim() || null); onChange(approve ? APPROVED_NOTE : REJECTED_NOTE); } catch (x) { setErr(x.message); onChange(); } finally { setBusy(false); }
  }
  return (
    <div className="card" data-testid="approval">
      <div className="acts" style={{ justifyContent: "space-between" }}>
        <h2 style={{ margin: 0 }}>{actionTitle(a.tool_id)}</h2>
        <span><span title={RISK_HELP[a.risk] || ""} className={`pill ${RISK_TONES[a.risk] || "off"}`}>{RISK_LABELS[a.risk] || a.risk}</span> <span className={`pill ${APPROVAL_TONES[a.status] || "off"}`}>{APPROVAL_LABELS[a.status] || a.status}</span></span>
      </div>
      <p style={{ color: "var(--text)", margin: "6px 0" }}>{approvalSentence(a.tool_id)}</p>
      <p className="hint">{a.agent ? `Requested by the ${a.agent.replace(/_/g, " ")}` : `Requested by ${inSentence(whoLabel(a.requested_by, members, meId, "you"))}`} · {when(a.created_at)}
        {a.status === "PENDING" && a.expires_at ? ` · expires ${when(a.expires_at)}` : ""}
        {a.decided_at ? ` · decided ${when(a.decided_at)}` : ""}{a.reason ? ` · note: ${a.reason}` : ""}</p>
      {a.input && <button className="btn-s" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide details" : "Review details"}</button>}
      {open && (<table className="t" style={{ marginTop: 8 }}><tbody>
        {lines.length === 0 ? <tr><td className="hint">No details were attached.</td></tr> : lines.map((l) => <tr key={l.key}><th>{l.label}</th><td style={{ wordBreak: "break-word" }}>{l.value}</td></tr>)}
      </tbody></table>)}
      {a.status === "PENDING" && !a.can_decide && <p className="hint" style={{ marginTop: 8 }}>This is waiting for a workspace admin. You cannot approve a request you made yourself.</p>}
      {a.can_decide && (<div style={{ marginTop: 10 }}>
        <label className="f" htmlFor={`n-${a.id}`}>Note (optional)</label>
        <input id={`n-${a.id}`} className="auth-input" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
        <div className="acts" style={{ marginTop: 8 }}>
          <button className="btn-s" disabled={busy} onClick={() => decide(true)}>Approve</button>
          <button className="btn-s danger" disabled={busy} onClick={() => decide(false)}>Reject</button>
        </div>
      </div>)}
      {err && <div className="msg err" role="alert">{err}</div>}
    </div>
  );
}

function Inbox({ wsId }) {
  const { user } = useAuth(); const members = useMemberNames(wsId);
  const [items, setItems] = useState(null); const [err, setErr] = useState(""); const [notice, setNotice] = useState("");
  const load = useCallback((msg) => { if (typeof msg === "string") setNotice(msg); return api.approvals(wsId).then((r) => { setItems(r); setErr(""); }).catch((e) => setErr(e.message)); }, [wsId]);
  useEffect(() => { setItems(null); setNotice(""); load(); }, [load]);
  if (err && !items) return <div className="msg err" role="alert">{err}</div>;
  if (!items) return <p className="hint">Loading…</p>;
  const { pending, decidable } = inboxCounts(items);
  const waiting = items.filter((a) => a.status === "PENDING"), past = items.filter((a) => a.status !== "PENDING");
  return (
    <>
      <p style={{ color: "var(--text-2)" }}>{pending === 0 ? "Nothing is waiting for approval." : `${pending} waiting${decidable < pending ? `, ${decidable} for you to decide` : ""}.`}</p>
      {notice && <div className="msg ok" role="status" data-testid="decision-notice">{notice}</div>}
      {err && <div className="msg err" role="alert">{err}</div>}
      {waiting.map((a) => <Item key={a.id} a={a} wsId={wsId} onChange={load} members={members} meId={user && user.id} />)}
      {past.length > 0 && <h2 style={{ marginTop: 24 }}>Earlier</h2>}
      {past.map((a) => <Item key={a.id} a={a} wsId={wsId} onChange={load} members={members} meId={user && user.id} />)}
    </>
  );
}

function Activity({ wsId }) {
  const { user } = useAuth();
  const { current } = useWorkspace();
  const [items, setItems] = useState(null); const [err, setErr] = useState(""); const members = useMemberNames(wsId);
  const [exporting, setExporting] = useState(false); const [exportMsg, setExportMsg] = useState(null);
  const [from, setFrom] = useState(""); const [to, setTo] = useState("");
  const badRange = rangeError(from, to);
  const exportCsv = async () => {
    setExporting(true); setExportMsg(null);
    try {
      const body = rangeBody(from, to);
      const res = await api.exportActivity(wsId, body);   // asked fresh, so the file is not older than the click
      downloadCsv(buildAuditCsv(res.events, members), auditFilename(current.name, new Date(), body));
      const n = res.events.length;
      setExportMsg({ ok: true, text: `Downloaded ${n} event${n === 1 ? "" : "s"}${res.truncated ? ` (the most recent ${EXPORT_LIMIT} in this range; choose fewer days to get the older ones)` : ""}.` });
    } catch (e) { setExportMsg({ ok: false, text: e.message }); } finally { setExporting(false); }
  };
  useEffect(() => { setItems(null); api.activity_workspace(wsId).then(setItems).catch((e) => setErr(e.message)); }, [wsId]);
  if (err) return <div className="msg err" role="alert">{err}</div>;
  if (!items) return <p className="hint">Loading…</p>;
  return (
    <div className="card">
      <h2>What happened</h2>
      <div className="acts" style={{ marginBottom: 10 }}>
        <label className="hint">From <input type="date" aria-label="From date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} /></label>
        <label className="hint">To <input type="date" aria-label="To date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} /></label>
        <button className="btn-s" onClick={exportCsv} disabled={exporting || !!badRange}>{exporting ? "Preparing…" : "Download as CSV"}</button>
        <span className="hint">{badRange || `Leave the dates empty for the most recent events. Up to ${EXPORT_LIMIT} per file (UTC days), codes and ids only, no content. Each download is recorded.`}</span>
      </div>
      {exportMsg && <div className={`msg ${exportMsg.ok ? "ok" : "err"}`} role={exportMsg.ok ? "status" : "alert"} data-testid="export-notice">{exportMsg.text}</div>}
      {items.length === 0 ? <p className="hint">No activity yet.</p> : (
        <table className="t"><thead><tr><th>When</th><th>What</th><th>Who</th></tr></thead>
          <tbody>{items.map((e) => (<tr key={e.id}><td>{when(e.created_at)}</td>
            <td>{eventLabel(e.event_type)}<div className="hint">{detailText(e.details)}</div></td>
            <td className="hint">{whoLabel(e.actor, members, user && user.id)}</td></tr>))}</tbody></table>)}
    </div>
  );
}

export default function ApprovalsPage() {
  const { current, can } = useWorkspace();
  const canAudit = can("audit:read");
  const [tab, setTab] = useState("inbox");
  return (
    <>
      <h1>Approvals & activity</h1>
      <PageHelp id="approvals" />
      <p style={{ color: "var(--text-2)" }}>Risky actions in <strong>{current.name}</strong> wait here until a person approves them.</p>
      {canAudit && (<div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "inbox"} onClick={() => setTab("inbox")}>Approvals</button>
        <button role="tab" aria-selected={tab === "activity"} onClick={() => setTab("activity")}>Activity</button>
      </div>)}
      {tab === "inbox" || !canAudit ? <Inbox wsId={current.id} /> : <Activity wsId={current.id} />}
    </>
  );
}
