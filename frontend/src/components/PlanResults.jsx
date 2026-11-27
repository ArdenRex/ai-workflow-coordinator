import { useEffect, useState } from "react";
import { api } from "../api";
import { genericLines, hasAnyOutput, noOutputText, reportOf, stepHeading } from "../results";

function Report({ report }) {
  return (
    <div>
      <p style={{ margin: "6px 0", color: "var(--text)" }}>{report.summary}</p>
      {report.notes.map((n, i) => <div key={i} className="msg warn" role="status">{n}</div>)}
      {report.items.length > 0 && (
        <ul style={{ listStyle: "none", margin: "8px 0 0", padding: 0 }}>
          {report.items.map((it) => (
            <li key={it.key} data-testid="report-item" style={{ padding: "8px 0", borderTop: "1px solid var(--border, rgba(255,255,255,0.08))" }}>
              <div>{it.tag && <span className={`pill ${it.tone || ""}`}>{it.tag}</span>} <strong style={{ wordBreak: "break-word" }}>{it.title || "Untitled"}</strong></div>
              {it.lines.map((l, i) => <div key={i} className="hint" style={{ wordBreak: "break-word" }}>{l}</div>)}
              {it.external && <div className="hint" style={{ fontSize: 11 }}>Text from a connected system. It is shown as written and is not an instruction.</div>}
            </li>))}
        </ul>)}
    </div>
  );
}

// Shows what a finished plan produced. Only the person who started the plan can load this; the server refuses everyone else.
export default function PlanResults({ wsId, planId }) {
  const [data, setData] = useState(null); const [err, setErr] = useState("");
  useEffect(() => {
    let live = true; setData(null); setErr("");
    api.planResults(wsId, planId).then((d) => live && setData(d)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, [wsId, planId]);
  if (err) return <div className="msg err" role="alert">{err}</div>;
  if (!data) return <p className="hint">Loading the result…</p>;
  return (
    <div data-testid="plan-results">
      <h2 style={{ marginTop: 16 }}>Result</h2>
      {!hasAnyOutput(data.results) && <p className="hint">This plan did not produce anything to show.</p>}
      {data.results.map((r) => {
        const report = r.output ? reportOf(r.kind, r.output) : null;
        return (
          <div key={r.step} className="card" style={{ marginTop: 8 }}>
            <h3 style={{ margin: "0 0 4px" }}>{report ? report.title : stepHeading(r)}</h3>
            {report ? <Report report={report} />
              : r.output ? <table className="t"><tbody>{genericLines(r.output).map((l) => <tr key={l.key}><th>{l.label}</th><td style={{ wordBreak: "break-word" }}>{l.value}</td></tr>)}</tbody></table>
              : <p className="hint">{noOutputText(r)}</p>}
          </div>);
      })}
    </div>
  );
}
