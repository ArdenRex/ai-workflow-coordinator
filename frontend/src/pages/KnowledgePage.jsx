import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useWorkspace } from "../auth/WorkspaceContext";
import PageHelp from "../components/PageHelp";
import { addableKinds, documentId, FRESH_LABELS, FRESH_TONES, INGEST_TEXT, KIND_HELP, KIND_LABELS, MAX_CONTENT, MAX_DOC_CHARS, MAX_TITLE, sourceText, ttlFromDays, validateDocument, validateNote } from "../knowledge";
import { useAuth } from "../auth/AuthContext";
import { useMemberNames, whoLabel } from "../team";

const when = (s) => (s ? new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`).toLocaleDateString() : "—");

function Entry({ it, nameOf, onDelete, canDelete }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="card" data-testid="memory-item">
      <div className="acts" style={{ justifyContent: "space-between" }}>
        <h2 style={{ margin: 0 }}>{it.title}</h2>
        <span><span className="pill off">{KIND_LABELS[it.kind] || it.kind}</span> <span className={`pill ${FRESH_TONES[it.freshness] || "off"}`}>{FRESH_LABELS[it.freshness] || it.freshness}</span></span>
      </div>
      <p className="hint" style={{ margin: "6px 0" }}>{sourceText(it.source, nameOf)} · saved {when(it.observed_at)}{it.expires_at ? ` · forgotten ${when(it.expires_at)}` : ""}</p>
      <div className="acts"><button className="btn-s" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide text" : "Show text"}</button>
        {canDelete && <button className="btn-s danger" onClick={() => onDelete(it)}>Remove</button>}</div>
      {open && <p style={{ whiteSpace: "pre-wrap", wordBreak: "break-word", marginTop: 8 }}>{it.content}</p>}
      {it.stale && <p className="hint">This may be out of date. Check it before relying on it.</p>}
    </div>
  );
}

export default function KnowledgePage() {
  const { current, can } = useWorkspace(); const { user } = useAuth(); const wsId = current.id;
  const members = useMemberNames(wsId); const nameOf = (id) => whoLabel(id, members, user.id, "you");
  const canWrite = can("memory:write"), canManage = can("memory:manage");
  const [kind, setKind] = useState(""); const [items, setItems] = useState(null); const [docs, setDocs] = useState(null);
  const [err, setErr] = useState(""); const [ok, setOk] = useState("");
  const load = useCallback(() => Promise.all([api.memoryList(wsId, kind), api.documents(wsId)]).then(([i, d]) => { setItems(i); setDocs(d); setErr(""); }).catch((e) => setErr(e.message)), [wsId, kind]);
  const canRead = can("memory:read");
  useEffect(() => { if (canRead) { setItems(null); load(); } }, [canRead, load]);

  // search
  const [q, setQ] = useState(""); const [hits, setHits] = useState(null); const [sBusy, setSBusy] = useState(false);
  async function search(e) {
    e.preventDefault(); if (!q.trim()) return; setSBusy(true); setErr("");
    try { setHits(await api.memorySearch(wsId, q.trim())); } catch (x) { setErr(x.message); } finally { setSBusy(false); }
  }
  // add note
  const kinds = addableKinds(canManage);
  const [nKind, setNKind] = useState(kinds[0]); const [nTitle, setNTitle] = useState(""); const [nText, setNText] = useState(""); const [nDays, setNDays] = useState("");
  const [nBusy, setNBusy] = useState(false); const [nProblems, setNProblems] = useState([]);
  async function addNote(e) {
    e.preventDefault(); setOk(""); setErr("");
    const p = validateNote({ title: nTitle, content: nText, days: nDays }); setNProblems(p); if (p.length) return;
    setNBusy(true);
    try { await api.memoryCreate(wsId, { kind: nKind, title: nTitle.trim(), content: nText.trim(), tags: [], ttl_seconds: ttlFromDays(nDays) }); setNTitle(""); setNText(""); setNDays(""); setOk("Saved. The AI can use this from now on."); await load(); }
    catch (x) { setErr(x.message); } finally { setNBusy(false); }
  }
  // add document
  const [dTitle, setDTitle] = useState(""); const [dText, setDText] = useState(""); const [dBusy, setDBusy] = useState(false); const [dProblems, setDProblems] = useState([]);
  async function addDoc(e) {
    e.preventDefault(); setOk(""); setErr("");
    const p = validateDocument({ title: dTitle, text: dText }); setDProblems(p); if (p.length) return;
    setDBusy(true);
    try { const r = await api.putDocument(wsId, documentId(dTitle), { title: dTitle.trim(), text: dText, kind: "knowledge", tags: [] }); setDTitle(""); setDText(""); setOk(INGEST_TEXT[r.status] || "Document saved."); await load(); }
    catch (x) { setErr(x.message); } finally { setDBusy(false); }
  }
  async function removeItem(it) {
    if (!window.confirm(`Remove "${it.title}"? The AI will forget it and this cannot be undone.`)) return;
    setOk(""); setErr(""); try { await api.memoryDelete(wsId, it.id); setOk("Removed."); await load(); } catch (x) { setErr(x.message); await load(); }
  }
  async function removeDoc(d) {
    if (!window.confirm(`Remove the document "${d.title || d.document_id}" and everything the AI learned from it? This cannot be undone.`)) return;
    setOk(""); setErr(""); try { await api.deleteDocument(wsId, d.document_id); setOk("Document removed."); await load(); } catch (x) { setErr(x.message); await load(); }
  }

  if (!canRead) return (<><h1>Knowledge</h1><div className="card"><p className="hint">Your role cannot see the knowledge the AI holds. Ask a workspace admin if you need access.</p></div></>);
  return (
    <>
      <h1>Knowledge</h1><PageHelp id="knowledge" />
      {err && <div className="msg err" role="alert">{err}</div>}
      {ok && <div className="msg ok" role="status">{ok}</div>}
      <div className="card"><h2>What does the AI know about…?</h2>
        <form onSubmit={search} className="acts"><label className="f" htmlFor="k-q">Topic</label>
          <input id="k-q" className="auth-input" style={{ flex: 1, minWidth: 180 }} value={q} maxLength={500} onChange={(e) => setQ(e.target.value)} />
          <button className="btn-s" disabled={sBusy || !q.trim()}>Search</button></form>
        {hits && (hits.hits.length === 0 ? <p className="hint">Nothing found for that. The AI does not know about it yet.</p> : (<>
          {hits.has_stale && <p className="hint">Some of these may be out of date.</p>}
          {hits.hits.map((h) => (<div key={h.id} style={{ marginTop: 8 }}><strong>{h.title}</strong> <span className={`pill ${FRESH_TONES[h.freshness] || "off"}`}>{FRESH_LABELS[h.freshness] || h.freshness}</span>
            <div className="hint">{sourceText(h.source, nameOf)}</div><div style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{h.content}</div></div>))}</>))}
      </div>
      {canWrite && (<div className="card"><h2>Tell the AI something</h2>
        <form onSubmit={addNote}>
          <label className="f" htmlFor="n-kind">What kind of note?</label>
          <select id="n-kind" className="auth-input" value={nKind} onChange={(e) => setNKind(e.target.value)}>{kinds.map((k) => <option key={k} value={k}>{KIND_LABELS[k]}</option>)}</select>
          <p className="hint">{KIND_HELP[nKind]}</p>
          <label className="f" htmlFor="n-title">Title</label><input id="n-title" className="auth-input" value={nTitle} maxLength={MAX_TITLE} onChange={(e) => setNTitle(e.target.value)} />
          <label className="f" htmlFor="n-text">Text</label><textarea id="n-text" className="auth-input" rows={4} value={nText} maxLength={MAX_CONTENT} onChange={(e) => setNText(e.target.value)} />
          <label className="f" htmlFor="n-days">Forget after how many days? (optional)</label><input id="n-days" className="auth-input" style={{ width: 120 }} inputMode="numeric" value={nDays} maxLength={4} onChange={(e) => setNDays(e.target.value)} />
          <p className="hint">Do not paste passwords or keys. They are refused.</p>
          {nProblems.length > 0 && <div className="msg err" role="alert">{nProblems.map((p) => <div key={p}>{p}</div>)}</div>}
          <div className="acts" style={{ marginTop: 8 }}><button className="btn-s" disabled={nBusy}>Save</button></div>
        </form></div>)}
      {canManage && (<div className="card"><h2>Add a document</h2>
        <p className="hint">Paste the text of a policy, price list or FAQ. The AI splits it into pieces and remembers where each came from. Plain text only.</p>
        <form onSubmit={addDoc}>
          <label className="f" htmlFor="d-title">Document title</label><input id="d-title" className="auth-input" value={dTitle} maxLength={100} onChange={(e) => setDTitle(e.target.value)} />
          <label className="f" htmlFor="d-text">Text</label><textarea id="d-text" className="auth-input" rows={6} value={dText} maxLength={MAX_DOC_CHARS} onChange={(e) => setDText(e.target.value)} />
          {dProblems.length > 0 && <div className="msg err" role="alert">{dProblems.map((p) => <div key={p}>{p}</div>)}</div>}
          <div className="acts" style={{ marginTop: 8 }}><button className="btn-s" disabled={dBusy}>Add document</button></div>
        </form></div>)}
      {docs && docs.length > 0 && (<div className="card"><h2>Documents</h2>
        {docs.map((d) => (<div key={d.document_id} className="acts" style={{ justifyContent: "space-between", margin: "6px 0" }} data-testid="document">
          <span>{d.title || d.document_id} <span className="hint">· {d.chunks} {d.chunks === 1 ? "piece" : "pieces"} · {when(d.observed_at)}</span></span>
          {canManage && <button className="btn-s danger" onClick={() => removeDoc(d)}>Remove</button>}</div>))}</div>)}
      <h2>Everything the AI knows</h2>
      <div className="acts"><label className="f" htmlFor="k-kind">Show</label>
        <select id="k-kind" className="auth-input" style={{ width: "auto" }} value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Everything</option>{["knowledge", "operational", "preference"].map((k) => <option key={k} value={k}>{KIND_LABELS[k]}</option>)}</select></div>
      {items === null ? (err ? null : <p className="hint">Loading…</p>) : items.length === 0 ? <p className="hint">Nothing here yet. Add a note or a document above so the AI knows your business.</p>
        : items.map((it) => <Entry key={it.id} it={it} nameOf={nameOf} onDelete={removeItem} canDelete={it.kind === "knowledge" ? canManage : canWrite} />)}
    </>
  );
}
