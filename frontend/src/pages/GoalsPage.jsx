import PageHelp from "../components/PageHelp";
import PlanResults from "../components/PlanResults";
import { useAuth } from "../auth/AuthContext";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import { approvalVerdict, DECOMPOSITION_TEXT, headlineOf, hintForError, isActive, isFinished, isWaitingApproval, MAX_AUTO_RESUMES, newKey, PLAN_LABELS, planTitle, RESUME_POLL_MS, STEP_LABELS, stepOrder, TONES } from "../plans";

const when = (s) => (s ? new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`).toLocaleString() : "—");
const Pill = ({ text, tone }) => <span className={`pill ${tone || ""}`}>{text}</span>;

function QuickTasks({ wsId, templates, onProposal }) {
  const [busy, setBusy] = useState(""); const [err, setErr] = useState(null); const [info, setInfo] = useState("");
  async function start(t) {
    setBusy(t.key); setErr(null); setInfo("");
    try {
      const r = await api.createPlan(wsId, t.goal, newKey(), t.key);
      if (r.decomposition === "planned") onProposal({ goal: t.goal, planId: r.plan.id, steps: r.proposed_steps || [], message: r.message });
      else setInfo(r.message || DECOMPOSITION_TEXT[r.decomposition] || "No plan was created.");
    } catch (x) { setErr({ text: x.message, hint: hintForError(x) }); } finally { setBusy(""); }
  }
  if (!templates || templates.length === 0) return null;
  return (
    <div className="card">
      <h2>Quick tasks</h2>
      <p className="hint">One click. You still review the plan before anything runs.</p>
      <div className="acts" style={{ marginTop: 8, flexWrap: "wrap" }}>
        {templates.map((t) => <button key={t.key} type="button" className="btn-s" title={t.description} disabled={!!busy} onClick={() => start(t)}>{busy === t.key ? "Planning…" : t.title}</button>)}
      </div>
      {err && <div className="msg err" role="alert">{err.text}{err.hint && <div>{err.hint}</div>}</div>}
      {info && <div className="msg warn" role="status">{info}</div>}
    </div>
  );
}

function Composer({ wsId, onProposal }) {
  const [goal, setGoal] = useState(""); const [busy, setBusy] = useState(false); const [err, setErr] = useState(null); const [info, setInfo] = useState(null);
  const key = useRef(newKey());
  async function submit(e) {
    e.preventDefault(); setBusy(true); setErr(null); setInfo(null);
    try {
      const r = await api.createPlan(wsId, goal.trim(), key.current);
      if (r.decomposition === "planned") { onProposal({ goal: goal.trim(), planId: r.plan.id, steps: r.proposed_steps || [], message: r.message }); setGoal(""); key.current = newKey(); }
      else setInfo({ text: r.message || DECOMPOSITION_TEXT[r.decomposition] || "No plan was created.", missing: r.missing_information || [] });
    } catch (x) { setErr({ text: x.message, hint: hintForError(x) }); } finally { setBusy(false); }
  }
  return (
    <form className="card" onSubmit={submit}>
      <h2>Give the AI a goal</h2>
      <p className="hint">Describe what you want done. You will see the plan and approve it before anything runs.</p>
      <label className="f" htmlFor="goal">Goal</label>
      <textarea id="goal" className="auth-input" rows={3} maxLength={4000} value={goal} onChange={(e) => { setGoal(e.target.value); key.current = newKey(); }} placeholder="e.g. Summarise what needs my attention this week" />
      {err && <div className="msg err" role="alert">{err.text}{err.hint && <div>{err.hint}</div>}</div>}
      {info && <div className="msg warn" role="status">{info.text}{info.missing.length > 0 && <ul style={{ margin: "6px 0 0 18px" }}>{info.missing.map((m, i) => <li key={i}>{m}</li>)}</ul>}</div>}
      <button className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={busy || !goal.trim()}>{busy ? "Planning…" : "Create plan"}</button>
    </form>
  );
}

function Proposal({ wsId, p, onRan, onDiscard }) {
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  async function run() { setBusy(true); setErr(""); try { const r = await api.runPlan(wsId, p.planId, p.goal, p.steps); onRan(r.plan, { planId: p.planId, goal: p.goal, steps: p.steps }); } catch (x) { setErr(x.message); } finally { setBusy(false); } }
  async function discard() { setBusy(true); try { await api.cancelPlan(wsId, p.planId); } catch (_) { /* nothing ran; the plan stays queued */ } onDiscard(); }
  return (
    <div className="card">
      <h2>Review the plan</h2>
      <p className="hint">{p.message}</p>
      <p style={{ margin: "10px 0", color: "var(--text-2)" }}><strong style={{ color: "var(--text)" }}>Goal:</strong> {p.goal}</p>
      <ol className="steps">{p.steps.map((s) => (
        <li key={s.id}><div><strong>{s.id}</strong> <Pill text={s.agent_id} /> {s.depends_on.length > 0 && <span className="hint">after {s.depends_on.join(", ")}</span>}</div>
          <div style={{ color: "var(--text-2)" }}>{s.instruction}</div></li>))}</ol>
      <p className="hint">Steps that change something outside still stop and wait for a human approval.</p>
      {err && <div className="msg err" role="alert">{err}</div>}
      <div className="acts" style={{ marginTop: 12 }}>
        <button className="btn" style={{ width: "auto", padding: "10px 18px", marginTop: 0 }} disabled={busy} onClick={run}>{busy ? "Starting…" : "Approve and run"}</button>
        <button className="btn-s" disabled={busy} onClick={discard}>Discard</button>
      </div>
    </div>
  );
}

function PlanDetail({ wsId, planId, initial, resume, onChanged, onResumeDone }) {
  const { user } = useAuth();
  const [plan, setPlan] = useState(initial || null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const [autoStopped, setAutoStopped] = useState(false);
  const inflight = useRef(false); const autoResumes = useRef(0);
  const planRef = useRef(initial || null);       // always the newest plan, so a timer tick never acts on a stale one
  const update = useCallback((p) => { planRef.current = p; setPlan(p); }, []);
  const load = useCallback(() => api.plan(wsId, planId).then((p) => { update(p); setErr(""); return p; }).catch((x) => setErr(x.message)), [wsId, planId, update]);
  useEffect(() => { update(initial || null); load(); }, [load]);
  useEffect(() => {
    if (!plan || !isActive(plan)) return undefined;
    const t = setInterval(() => { load().then((p) => p && !isActive(p) && onChanged()); }, 3000);
    return () => clearInterval(t);
  }, [plan, load, onChanged]);

  const waiting = isWaitingApproval(plan);
  const canResume = waiting && !!resume && resume.planId === planId;
  // Continues the plan with the goal and steps the person reviewed. Safe to call at any time: the server re-checks the
  // approval and leaves a step waiting if nobody has decided yet.
  const continueRun = useCallback(async () => {
    if (!resume || inflight.current || !isWaitingApproval(planRef.current)) return;
    inflight.current = true; setBusy(true); setErr("");
    try {
      const r = await api.runPlan(wsId, planId, resume.goal, resume.steps);
      update(r.plan);
      if (!isWaitingApproval(r.plan)) onChanged();
    } catch (x) { setErr(x.message); } finally { inflight.current = false; setBusy(false); }
  }, [wsId, planId, resume, onChanged, update]);
  useEffect(() => {
    if (!canResume || autoStopped) return undefined;
    const t = setInterval(async () => {
      if (inflight.current || !isWaitingApproval(planRef.current)) return;
      try {
        const list = await api.approvals(wsId, 200);
        if (approvalVerdict(planRef.current, list) !== "decided") return;
        if (autoResumes.current >= MAX_AUTO_RESUMES) { setAutoStopped(true); return; }
        autoResumes.current += 1;
        await continueRun();
      } catch (_) { /* a failed check is retried on the next tick */ }
    }, RESUME_POLL_MS);
    return () => clearInterval(t);
  }, [canResume, autoStopped, wsId, continueRun]);
  useEffect(() => { if (plan && isFinished(plan) && onResumeDone) onResumeDone(); }, [plan, onResumeDone]);   // the goal text leaves memory once the plan is over

  async function cancel() { setBusy(true); try { update(await api.cancelPlan(wsId, planId)); onChanged(); } catch (x) { setErr(x.message); } finally { setBusy(false); } }
  if (err && !plan) return <div className="msg err" role="alert">{err}</div>;
  if (!plan) return <p className="hint">Loading…</p>;
  const head = headlineOf(plan); const s = plan.summary;
  return (
    <div className="card">
      <h2>{planTitle(plan)} <Pill text={PLAN_LABELS[head] || head} tone={TONES[head]} /></h2>
      <p className="hint">Started {when(plan.started_at || plan.created_at)}{plan.finished_at ? ` · finished ${when(plan.finished_at)}` : ""}</p>
      {s && <p style={{ margin: "8px 0", color: "var(--text-2)" }}>{s.finished_steps} of {s.total_steps} steps finished</p>}
      {waiting && s && s.needs_attention.approvals.length > 0 && (canResume
        ? <div className="msg warn" role="status" data-testid="resume-note">{s.needs_attention.approvals.length} step(s) are waiting for a workspace admin to approve.{" "}
            {autoStopped ? "Automatic continuing stopped after several tries. Press Continue now." : "This plan carries on by itself once they decide. Keep this page open."}</div>
        : <div className="msg warn" role="status" data-testid="resume-note">{s.needs_attention.approvals.length} step(s) are waiting for a workspace admin to approve. A plan can only carry on from the page where it was started, because your goal is never stored. If you have left that page, cancel this plan and ask again once the approval is decided.</div>)}
      <table className="t"><thead><tr><th>Step</th><th>Agent</th><th>Status</th><th>Detail</th></tr></thead>
        <tbody>{stepOrder(plan.steps).map((st) => (
          <tr key={st.key}><td>{st.key}{st.depends_on.length > 0 && <div className="hint">after {st.depends_on.join(", ")}</div>}</td><td>{st.agent_id}</td>
            <td><Pill text={STEP_LABELS[st.status] || st.status} tone={TONES[st.status]} /></td>
            <td style={{ color: "var(--text-3)" }}>{st.error_code ? st.error_code.replace(/_/g, " ") : st.result && st.result.outcome ? String(st.result.outcome).replace(/_/g, " ") : "—"}</td></tr>))}</tbody></table>
      {err && <div className="msg err" role="alert">{err}</div>}
      {isFinished(plan) && s && s.counts && s.counts.succeeded > 0 && user && plan.requested_by === user.id && <PlanResults wsId={wsId} planId={planId} />}
      {isActive(plan) && (<div className="acts" style={{ marginTop: 12 }}>
        {canResume && <button className="btn-s" disabled={busy} onClick={() => { autoResumes.current = 0; setAutoStopped(false); continueRun(); }}>{busy ? "Checking…" : "Continue now"}</button>}
        <button className="btn-s danger" disabled={busy || plan.cancel_requested} onClick={cancel}>{plan.cancel_requested ? "Cancelling…" : "Cancel plan"}</button>
      </div>)}
    </div>
  );
}

export default function GoalsPage() {
  const { current, can } = useWorkspace();
  const [plans, setPlans] = useState(null); const [err, setErr] = useState("");
  const [templates, setTemplates] = useState(null);
  const [proposal, setProposal] = useState(null); const [selected, setSelected] = useState(null); const [ran, setRan] = useState(null);
  const [resume, setResume] = useState(null);      // goal and reviewed steps, in memory only, so a paused plan can carry on
  const load = useCallback(() => api.plans(current.id).then(setPlans).catch((e) => setErr(e.message)), [current.id]);
  useEffect(() => { setPlans(null); setProposal(null); setSelected(null); setResume(null); load(); }, [load]);
  useEffect(() => { if (can("agent:run")) api.planTemplates(current.id).then(setTemplates).catch(() => setTemplates(null)); }, [current.id]); // eslint-disable-line
  const clearResume = useCallback(() => setResume(null), []);
  if (!can("agent:run")) return (<><h1>Goals &amp; plans</h1><div className="msg err">Your role in this workspace cannot run plans. Ask a workspace admin.</div></>);
  return (
    <>
      <h1>Goals &amp; plans</h1>
      <PageHelp id="goals" />
      <p style={{ color: "var(--text-2)" }}>Tell the AI what you want done in <strong>{current.name}</strong>.</p>
      {!proposal && <QuickTasks wsId={current.id} templates={templates} onProposal={(p) => { setProposal(p); setSelected(null); load(); }} />}
      {!proposal && <Composer wsId={current.id} onProposal={(p) => { setProposal(p); setSelected(null); load(); }} />}
      {proposal && <Proposal wsId={current.id} p={proposal} onDiscard={() => { setProposal(null); load(); }} onRan={(plan, data) => { setProposal(null); setRan(plan); setResume(data); setSelected(plan.id); load(); }} />}
      {selected && <PlanDetail key={selected} wsId={current.id} planId={selected} initial={ran && ran.id === selected ? ran : null} resume={resume} onChanged={load} onResumeDone={clearResume} />}
      <div className="card">
        <h2>Recent plans</h2>
        {err && <div className="msg err">{err}</div>}
        {!plans && !err && <p className="hint">Loading…</p>}
        {plans && (plans.length === 0 ? <p className="hint">No plans yet.</p> : (
          <table className="t"><thead><tr><th>Task</th><th>Created</th><th>Steps</th><th>Status</th><th /></tr></thead>
            <tbody>{plans.map((p) => (
              <tr key={p.id}><td>{planTitle(p)}</td><td>{when(p.created_at)}</td><td>{p.step_count}</td><td><Pill text={PLAN_LABELS[p.status] || p.status} tone={TONES[p.status]} /></td>
                <td><button className="btn-s" onClick={() => { setProposal(null); setSelected(p.id); }}>Open</button></td></tr>))}</tbody></table>))}
      </div>
    </>
  );
}
