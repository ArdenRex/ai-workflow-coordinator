import { useEffect, useState } from "react";
import { api } from "../api";
import TwoFactorCard from "../components/TwoFactorCard";
import { useAuth } from "../auth/AuthContext";
import PasswordInput from "../components/PasswordInput";
import DataRights from "../components/DataRights";
import { applyTheme, loadMode, MODES, saveMode } from "../appearance";

const LABELS = { register: "Account created", login: "Signed in", login_failed: "Failed sign-in", logout: "Signed out (all devices)",
  password_changed: "Password changed", password_change_failed: "Failed password change",
  data_exported: "Data downloaded", account_delete_failed: "Failed account deletion", workspace_deleted: "Workspace deleted", workspace_delete_failed: "Failed workspace deletion" };

export default function AccountPage() {
  const { user, remember, replaceToken } = useAuth();
  const [cur, setCur] = useState(""); const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false); const [msg, setMsg] = useState(null);
  const [mode, setMode] = useState(loadMode);
  const [vBusy, setVBusy] = useState(false); const [vMsg, setVMsg] = useState(null);
  async function sendConfirm() {
    setVBusy(true); setVMsg(null);
    try { const r = await api.requestEmailVerification(); setVMsg({ ok: true, text: r.detail || "A confirmation email is on its way." }); }
    catch (err) { setVMsg({ ok: false, text: err.message }); } finally { setVBusy(false); }
  }
  const [prefs, setPrefs] = useState(null); const [pErr, setPErr] = useState(""); const [pBusy, setPBusy] = useState(false);
  useEffect(() => { api.emailPreferences().then(setPrefs).catch(() => setPErr("Could not load your email settings.")); }, []);
  async function togglePref(key) {
    if (!prefs || pBusy) return;
    setPBusy(true); setPErr("");
    try { setPrefs(await api.setEmailPreferences({ [key]: !prefs[key] })); }
    catch (err) { setPErr(err.message || "Could not save that change."); } finally { setPBusy(false); }
  }
  const pick = (m) => { saveMode(m); applyTheme(m); setMode(m); };
  const [events, setEvents] = useState(null); const [evErr, setEvErr] = useState("");

  const loadActivity = () => api.activity(50).then(setEvents).catch((e) => setEvErr(e.message));
  useEffect(() => { loadActivity(); }, []);

  async function change(e) {
    e.preventDefault(); setBusy(true); setMsg(null);
    try {
      replaceToken(await api.changePassword(cur, next, remember), remember);
      setCur(""); setNext("");
      setMsg({ ok: true, text: "Password changed. You were signed out on every other device." });
      loadActivity();
    } catch (err) { setMsg({ ok: false, text: err.message }); }
    finally { setBusy(false); }
  }

  return (
    <>
      <h1>Account</h1>
      <p style={{ color: "var(--text-2)" }}>{user.email}</p>
      <div className="card">
        <h2>Email address</h2>
        {user.email_verified
          ? <p className="hint" role="status">Your email address is confirmed.</p>
          : (<>
              <p className="hint">Your email address is not confirmed yet. Confirming it lets you accept team invitations and receive alerts.</p>
              {vMsg && <div className={`msg ${vMsg.ok ? "ok" : "err"}`} role={vMsg.ok ? "status" : "alert"}>{vMsg.text}</div>}
              <button type="button" className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={vBusy} onClick={sendConfirm}>{vBusy ? "Sending…" : "Send confirmation email"}</button>
            </>)}
      </div>
      <TwoFactorCard />
      <div className="card">
        <h2>Email alerts</h2>
        <p className="hint">Choose which optional alerts you get as an owner or admin. Payment problems are always emailed to workspace owners.</p>
        {pErr && <div className="msg err" role="alert">{pErr}</div>}
        {prefs && (<>
          <label style={{ display: "flex", gap: 8, alignItems: "center", margin: "6px 0" }}><input type="checkbox" checked={prefs.email_approvals} disabled={pBusy} onChange={() => togglePref("email_approvals")} /> When AI actions are waiting for approval</label>
          <label style={{ display: "flex", gap: 8, alignItems: "center", margin: "6px 0" }}><input type="checkbox" checked={prefs.email_usage} disabled={pBusy} onChange={() => togglePref("email_usage")} /> When the monthly AI allowance is nearly or fully used</label>
        </>)}
      </div>
      <div className="card">
        <h2>Appearance</h2>
        <p className="hint">Saved in this browser only.</p>
        <div className="seg" role="group" aria-label="Colour theme">
          {MODES.map((m) => <button key={m.id} type="button" aria-pressed={mode === m.id} onClick={() => pick(m.id)}>{m.label}</button>)}
        </div>
      </div>
      <form className="card" onSubmit={change}>
        <h2>Change password</h2>
        <p className="hint">Changing it signs you out everywhere else. At least 10 characters, and different from the current one.</p>
        <label className="f" htmlFor="cur">Current password</label>
        <PasswordInput inputId="cur" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" />
        <label className="f" htmlFor="new">New password</label>
        <PasswordInput inputId="new" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" />
        {msg && <div className={`msg ${msg.ok ? "ok" : "err"}`} role="status">{msg.text}</div>}
        <button className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={busy || !cur || !next}>{busy ? "Saving…" : "Change password"}</button>
      </form>
      <DataRights />
      <div className="card">
        <h2>Recent account activity</h2>
        {evErr && <div className="msg err">{evErr}</div>}
        {!events && !evErr && <p className="hint">Loading…</p>}
        {events && (events.length === 0 ? <p className="hint">No activity yet.</p> : (
          <table className="t"><thead><tr><th>Event</th><th>Address</th><th>When</th></tr></thead>
            <tbody>{events.map((ev, i) => (
              <tr key={i}><td>{LABELS[ev.event_type] || ev.event_type}</td><td>{ev.ip || "—"}</td><td>{new Date(/Z|[+-]\d\d:?\d\d$/.test(ev.created_at) ? ev.created_at : `${ev.created_at}Z`).toLocaleString()}</td></tr>))}</tbody></table>))}
      </div>
    </>
  );
}
