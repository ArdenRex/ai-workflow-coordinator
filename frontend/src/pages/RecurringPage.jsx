import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import PageHelp from "../components/PageHelp";
import { CALENDAR_FREQ, calendarBody, calendarError, DAYS, definitionFor, FREQUENCIES, isActiveRun, RUN_LABELS, RUN_TONES, runDetails, localZone, scheduleState, scheduleText, schedulerStatus, taskName, tickSummary, TRIGGER_LABELS, workflowKey } from "../recurring";

const when = (s) => (s ? new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`).toLocaleString() : "—");

export default function RecurringPage() {
  const { current, can } = useWorkspace(); const wsId = current.id;
  const canRun = can("agent:run"), canManage = can("agent:manage");
  const [schedules, setSchedules] = useState(null); const [workflows, setWorkflows] = useState([]); const [runs, setRuns] = useState([]); const [open, setOpen] = useState({}); const [templates, setTemplates] = useState([]);
  const [err, setErr] = useState(""); const [ok, setOk] = useState(""); const [busy, setBusy] = useState(false);
  const [sched, setSched] = useState(null); const [tpl, setTpl] = useState(""); const [freq, setFreq] = useState("weekly"); const [days, setDays] = useState([0]); const [time, setTime] = useState("09:00"); const tz = localZone();
  const load = useCallback(() => Promise.all([api.schedules(wsId), api.workflows(wsId), api.workflowRuns(wsId), api.planTemplates(wsId), api.schedulerStatus(wsId).catch(() => null)])   // the status is extra: if it cannot be read, the page works without it
    .then(([s, w, r, t, h]) => { setSched(h); setSchedules(s); setWorkflows(w); setRuns(r); setTemplates(t); setTpl((cur) => cur || (t[0] && t[0].key) || ""); setErr(""); }).catch((e) => setErr(e.message)), [wsId]);
  useEffect(() => { if (canRun) { setSchedules(null); load(); } }, [canRun, load]);

  if (!canRun) return (<><h1>Recurring tasks</h1><div className="card"><p className="hint">Your role cannot run tasks, so recurring tasks are not available to you. Ask a workspace admin.</p></div></>);

  async function act(fn, done) { setBusy(true); setErr(""); setOk(""); try { const r = await fn(); if (done) setOk(typeof done === "function" ? done(r) : done); await load(); } catch (e) { setErr(e.message); await load(); } finally { setBusy(false); } }
  const isCal = freq === "calendar";
  const template = templates.find((t) => t.key === tpl), f = isCal ? CALENDAR_FREQ : FREQUENCIES.find((x) => x.key === freq);
  const existing = template && f && (schedules || []).find((s) => s.workflow_key === workflowKey(template.key, f.key) && s.interval_seconds === f.seconds);
  const calErr = isCal ? calendarError(days, time) : "";
  const toggleDay = (n) => setDays((cur) => (cur.includes(n) ? cur.filter((x) => x !== n) : [...cur, n]));
  const turnOn = () => act(async () => { await api.defineWorkflow(wsId, definitionFor(template, f)); return api.armSchedule(wsId, workflowKey(template.key, f.key), f.seconds, isCal ? calendarBody(days, time, tz) : undefined); },
    isCal ? `Saved. It runs on the chosen days at ${time} (${tz}).` : "Turned on. The first run happens one interval from now.");
  const turnOff = (s) => { if (window.confirm(`Turn off "${taskName(s.workflow_key, workflows)}"? It will stop running until you turn it on again.`)) act(() => api.disarmSchedule(wsId, s.workflow_key, s.interval_seconds), "Turned off."); };
  const turnBackOn = (s) => act(() => api.armSchedule(wsId, s.workflow_key, s.interval_seconds, s.weekdays ? calendarBody(s.weekdays, s.time, s.timezone) : undefined),
    s.weekdays ? "Turned on again. It runs on its chosen days." : "Turned on again. The first run happens one interval from now.");
  const runDue = () => act(() => api.workflowTick(wsId), tickSummary);
  const toggle = (r) => { if (open[r.id]) return setOpen((o) => ({ ...o, [r.id]: null })); setOpen((o) => ({ ...o, [r.id]: { loading: true } }));
    api.workflowRun(wsId, r.id).then((d) => setOpen((o) => ({ ...o, [r.id]: { lines: runDetails(d) } }))).catch(() => setOpen((o) => ({ ...o, [r.id]: { error: true } }))); };
  const cancel = (r) => { if (window.confirm("Stop this run? Work already done is kept.")) act(() => api.cancelWorkflowRun(wsId, r.id), "Run stopped."); };

  return (
    <>
      <h1>Recurring tasks</h1><PageHelp id="recurring" />
      {schedulerStatus(sched) && (() => { const ss = schedulerStatus(sched); return (<div className="acts" style={{ margin: "10px 0" }} data-testid="scheduler-status"><span className={`pill ${ss.tone}`}>{ss.label}</span><span className="hint" style={{ margin: 0 }}>{ss.detail}</span></div>); })()}
      <div className="msg" style={{ background: "rgba(232,163,61,0.12)", border: "1px solid rgba(232,163,61,0.45)" }} role="note">
        Recurring tasks only run when the platform's scheduler runs. If yours is not set up yet, tasks show as "Due" and an admin can press "Run due tasks now". Each task runs with the rights of the admin who turned it on, and anything risky still waits for approval.</div>
      {err && <div className="msg err" role="alert">{err}</div>}
      {ok && <div className="msg ok" role="status">{ok}</div>}
      <h2>Your recurring tasks</h2>
      {schedules === null ? (err ? null : <p className="hint">Loading…</p>) : schedules.length === 0 ? <p className="hint">Nothing is scheduled yet.{canManage ? " Add one below." : " An admin can add one."}</p>
        : schedules.map((s) => { const st = scheduleState(s); return (
          <div className="card" key={s.id} data-testid="schedule">
            <div className="acts" style={{ justifyContent: "space-between" }}><h2 style={{ margin: 0 }}>{taskName(s.workflow_key, workflows)}</h2><span className={`pill ${st.tone}`}>{st.label}</span></div>
            <p className="hint" style={{ margin: "6px 0" }}>{scheduleText(s)} · next run {s.enabled ? when(s.next_fire_at) : "—"} · last run {when(s.last_fired_at)} · started {s.fired_count} {s.fired_count === 1 ? "time" : "times"}</p>
            {st.detail && <p className="hint">{st.detail}</p>}
            {canManage && <div className="acts">{s.enabled ? <button className="btn-s danger" disabled={busy} onClick={() => turnOff(s)}>Turn off</button> : <button className="btn-s" disabled={busy} onClick={() => turnBackOn(s)}>Turn on again</button>}</div>}
          </div>); })}
      {canManage && (<div className="card"><h2>Add a recurring task</h2>
        <label className="f" htmlFor="r-task">Task</label>
        <select id="r-task" className="auth-input" value={tpl} onChange={(e) => setTpl(e.target.value)}>{templates.map((t) => <option key={t.key} value={t.key}>{t.title}</option>)}</select>
        {template && <p className="hint">{template.description}</p>}
        <label className="f" htmlFor="r-freq">How often</label>
        <select id="r-freq" className="auth-input" value={freq} onChange={(e) => setFreq(e.target.value)}>{FREQUENCIES.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}<option value="calendar">On chosen days and a time</option></select>
        {isCal ? (<>
          <div className="acts" role="group" aria-label="Days" style={{ margin: "8px 0" }}>{DAYS.map((d) => (<label key={d.n} className="hint" style={{ margin: 0 }}><input type="checkbox" aria-label={d.label} checked={days.includes(d.n)} onChange={() => toggleDay(d.n)} /> {d.label}</label>))}</div>
          <label className="f" htmlFor="r-time">At</label>
          <input id="r-time" type="time" className="auth-input" value={time} onChange={(e) => setTime(e.target.value)} />
          <p className="hint">{calErr || `Times use this computer's timezone (${tz}). It runs only on the chosen days, once a day at most, and never catches up on missed days.`}</p>
          {existing && <p className="hint">This task already has chosen days. Saving replaces them{existing.enabled ? "." : " and turns it back on."}</p>}
        </>) : (<>
          <p className="hint">It repeats on a fixed interval from the moment you turn it on. For certain weekdays or a time of day, choose "On chosen days and a time".</p>
          {existing && <p className="hint">This task is already set up with this frequency{existing.enabled ? "." : " but is off. Use \"Turn on again\" above."}</p>}
        </>)}
        <div className="acts"><button className="btn-s" disabled={busy || !template || !!calErr || (!isCal && !!existing)} onClick={turnOn}>{isCal && existing ? "Save" : "Turn on"}</button>
          <button className="btn-s" disabled={busy} onClick={runDue} title="Starts anything that is due in this workspace">Run due tasks now</button></div></div>)}
      <h2>Recent runs</h2>
      {runs.length === 0 ? <p className="hint">No runs yet.</p> : runs.slice(0, 20).map((r) => (
        <div className="card" key={r.id} data-testid="run"><div className="acts" style={{ justifyContent: "space-between" }}>
          <span>{taskName(r.workflow_key, workflows)} <span className="hint">· {TRIGGER_LABELS[r.trigger_type] || r.trigger_type} · {when(r.created_at)}</span></span>
          <span><span className={`pill ${RUN_TONES[r.status] || "off"}`}>{RUN_LABELS[r.status] || r.status}</span> {isActiveRun(r) && canManage && <button className="btn-s danger" disabled={busy} onClick={() => cancel(r)}>Stop</button>}</span></div>
          {r.status === "failed" && <p className="hint">This run did not finish. Check Approvals and Monitoring, then try again.</p>}
          <button className="btn-s" onClick={() => toggle(r)} aria-expanded={!!open[r.id]}>{open[r.id] ? "Hide what happened" : "What happened?"}</button>
          {open[r.id] && (<div data-testid="run-details">{open[r.id].loading ? <p className="hint">Loading…</p> : open[r.id].error ? <p className="hint">Could not load this run. Try again.</p>
            : open[r.id].lines.length === 0 ? <p className="hint">Nothing recorded for this run yet.</p> : open[r.id].lines.map((l, i) => <p className="hint" key={i}>{l}</p>)}</div>)}</div>))}
      <p className="hint">Press "What happened?" on a run to see what the AI did. Approvals a run needs appear in Approvals.</p>
    </>
  );
}
