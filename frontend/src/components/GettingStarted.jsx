import { useEffect, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import { buildChecklist, hiddenKey, isComplete, nextStep } from "../gettingStarted";

export default function GettingStarted({ onNavigate }) {
  const { current, can } = useWorkspace();
  const [data, setData] = useState(null);
  const [hidden, setHidden] = useState(() => window.localStorage.getItem(hiddenKey(current.id)) === "1");
  const canConnect = can("connection:write"), canRun = can("agent:run"), canRule = can("policy:read"), canInvite = can("member:manage");

  useEffect(() => {
    let live = true; setData(null);
    if (hidden) return undefined;                      // a hidden card makes no request at all
    api.onboarding(current.id).then((d) => { if (live) setData(d); })
      .catch(() => {});                               // a failed lookup just hides the card; Home still works
    return () => { live = false; };
  }, [current.id, hidden]);

  if (!data || hidden) return null;
  // The server answers null for what this role may not see; an unknown system step counts as done instead of nagging.
  const steps = buildChecklist({ canConnect, canRun, canRule, canInvite, hasSystem: data.has_system === null ? true : data.has_system,
    hasRule: data.has_rule, hasGoal: data.has_goal, hasTeammate: data.has_teammate });
  if (isComplete(steps)) return null;
  const next = nextStep(steps), done = steps.filter((s) => s.done).length;
  const hide = () => { window.localStorage.setItem(hiddenKey(current.id), "1"); setHidden(true); };
  return (
    <div className="card" aria-label="Getting started">
      <h2>Getting started</h2>
      <p className="hint">{done} of {steps.length} steps done</p>
      <ol style={{ listStyle: "none", padding: 0, margin: "12px 0 0" }}>
        {steps.map((s) => (
          <li key={s.id} style={{ padding: "10px 0", opacity: s.done ? 0.7 : 1 }}>
            <strong style={{ color: "var(--text)" }}>{s.done ? "✓ " : ""}{s.title}</strong>
            {!s.done && <div className="hint">{s.detail}</div>}
            {s === next && s.cta && <button className="btn" style={{ width: "auto", padding: "8px 16px", marginTop: 8 }} onClick={() => onNavigate(s.page)}>{s.cta}</button>}
          </li>
        ))}
      </ol>
      <button className="btn-s" onClick={hide}>Hide this</button>
    </div>
  );
}
