import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import PageHelp from "../components/PageHelp";
import { keptSettings, LEVELS, MAX_FAILS, MAX_RUNS, policyToForm, sameForm, validate, formToBody, WINDOWS, withLevel } from "../policy";

export default function PolicyPage() {
  const { current, can } = useWorkspace();
  const canRead = can("policy:read"), canEdit = can("policy:update");
  const [view, setView] = useState(null); const [form, setForm] = useState(null);
  const [err, setErr] = useState(""); const [ok, setOk] = useState(""); const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.policy(current.id).then((v) => { setView(v); setForm(policyToForm(v)); setErr(""); }).catch((e) => setErr(e.message)), [current.id]);
  useEffect(() => { if (canRead) { setView(null); setOk(""); load(); } }, [canRead, load]);

  if (!canRead) return (<><h1>AI rules</h1><div className="card"><p className="hint">The rules for how much the AI may do on its own are managed by workspace admins and owners.</p></div></>);
  if (err && !view) return <><h1>AI rules</h1><div className="msg err" role="alert">{err}</div></>;
  if (!view || !form) return <><h1>AI rules</h1><p className="hint">Loading…</p></>;

  const set = (patch) => { setOk(""); setForm((f) => ({ ...f, ...patch })); };
  const problems = validate(form), dirty = !sameForm(form, policyToForm(view)), kept = keptSettings(view);
  async function save() {
    setBusy(true); setErr(""); setOk("");
    try { const v = await api.setPolicy(current.id, formToBody(form, view)); setView(v); setForm(policyToForm(v)); setOk("Saved. The new rules apply to every action from now on."); }
    catch (e) { if (e.status === 409) await load(); setErr(e.message); } finally { setBusy(false); }
  }
  const disabled = !canEdit || busy;
  const WindowSelect = ({ id, value, onChange }) => (<select id={id} className="auth-input" style={{ width: "auto" }} value={value} disabled={disabled} onChange={(e) => onChange(Number(e.target.value))}>
    {WINDOWS.map((w) => <option key={w.seconds} value={w.seconds}>per {w.label}</option>)}</select>);
  return (
    <>
      <h1>AI rules</h1><PageHelp id="policy" />
      {!canEdit && <p className="hint">You can see these rules but only an admin or owner can change them.</p>}
      {view.is_default && <p className="hint">No rules have been saved yet, so the safe defaults apply: the AI reads on its own and asks before anything else.</p>}
      <div className="card"><h2>How much may the AI do on its own?</h2>
        <fieldset style={{ border: 0, padding: 0, margin: 0 }} disabled={disabled}><legend className="hint">Autonomy level</legend>
          {LEVELS.map((l) => (<label key={l.level} style={{ display: "block", margin: "8px 0" }}>
            <input type="radio" name="level" disabled={disabled} checked={form.level === l.level} onChange={() => set(withLevel(form, l.level))} /> <strong>Level {l.level}: {l.name}</strong>
            <div className="hint" style={{ marginLeft: 22 }}>{l.text}</div></label>))}
        </fieldset></div>
      <div className="card"><h2>Safeguards</h2>
        <label style={{ display: "block", margin: "6px 0" }}><input type="checkbox" checked={form.capOn} disabled={disabled} onChange={(e) => set({ capOn: e.target.checked })} /> Limit how many actions the AI may run</label>
        {form.capOn && (<div className="acts" style={{ marginLeft: 22 }}><label className="f" htmlFor="cap-max">At most</label>
          <input id="cap-max" className="auth-input" style={{ width: 110 }} inputMode="numeric" value={form.capMax} disabled={disabled} maxLength={6} onChange={(e) => set({ capMax: e.target.value })} />
          <WindowSelect id="cap-window" value={form.capWindow} onChange={(v) => set({ capWindow: v })} /></div>)}
        <label style={{ display: "block", margin: "10px 0 6px" }}><input type="checkbox" checked={form.escOn} disabled={disabled} onChange={(e) => set({ escOn: e.target.checked })} /> After repeated failures, ask me before the AI runs anything else</label>
        {form.escOn && (<div className="acts" style={{ marginLeft: 22 }}><label className="f" htmlFor="esc-n">After</label>
          <input id="esc-n" className="auth-input" style={{ width: 90 }} inputMode="numeric" value={form.escThreshold} disabled={disabled} maxLength={4} onChange={(e) => set({ escThreshold: e.target.value })} />
          <span className="hint">failed or blocked attempts</span><WindowSelect id="esc-window" value={form.escWindow} onChange={(v) => set({ escWindow: v })} /></div>)}
        <h2 style={{ marginTop: 16 }}>Who approves?</h2>
        <label style={{ display: "block", margin: "6px 0" }}><input type="checkbox" checked={form.routeMedium} disabled={disabled} onChange={(e) => set({ routeMedium: e.target.checked })} /> Only the owner may decide medium-risk requests</label>
        <label style={{ display: "block", margin: "6px 0" }}><input type="checkbox" checked={form.routeHigh} disabled={disabled} onChange={(e) => set({ routeHigh: e.target.checked })} /> Only the owner may decide high-risk requests</label>
        <p className="hint">If you turn these on, admins can no longer approve those requests. Make sure an owner is available.</p>
        <p className="hint">Limits: runs 1 to {MAX_RUNS}; failures 1 to {MAX_FAILS}. These rules only ever make the AI more careful; they never skip an approval.</p></div>
      {kept.length > 0 && <div className="card"><h2>Settings for single actions</h2><p className="hint">Already set for this workspace: {kept.join(", ")}. This screen keeps them as they are when you save. Saving below level 4 removes the pre-approved list.</p></div>}
      {problems.length > 0 && <div className="msg err" role="alert">{problems.map((p) => <div key={p}>{p}</div>)}</div>}
      {err && <div className="msg err" role="alert">{err}</div>}
      {ok && <div className="msg ok" role="status">{ok}</div>}
      {canEdit && (<div className="acts"><button className="btn-s" disabled={busy || !dirty || problems.length > 0} onClick={save}>Save rules</button>
        {dirty && <button className="btn-s" disabled={busy} onClick={() => { setForm(policyToForm(view)); setOk(""); setErr(""); }}>Undo changes</button>}</div>)}
    </>
  );
}
