import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth/AuthContext";
import { useWorkspace } from "../auth/WorkspaceContext";
import PasswordInput from "./PasswordInput";
import { accountDeleteReady, downloadJson, exportFilename, exportSummary, workspaceDeleteReady } from "../dataRights";

// B2: "Your data" on the Account page. Everyone can download their own data and delete their account; workspace owners can also
// download and delete the workspace. Deleting always re-asks for the password; the server enforces every rule again.
export default function DataRights() {
  const { endSession } = useAuth();
  const ws = useWorkspace();
  const current = ws && ws.current;
  const isOwner = !!(ws && ws.can && ws.can("workspace:delete"));
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState(null);
  const [panel, setPanel] = useState("");               // "", "account" or "workspace"
  const [pw, setPw] = useState(""); const [typed, setTyped] = useState("");
  const say = (ok, text) => setNote({ ok, text });
  const close = () => { setPanel(""); setPw(""); setTyped(""); };

  async function download(kind) {
    setBusy(kind); setNote(null);
    try {
      const data = kind === "workspace" ? await api.exportWorkspace(current.id) : await api.exportMyData();
      downloadJson(data, exportFilename(kind, current && current.name));
      say(true, exportSummary(data));
    } catch (e) { say(false, e.message); } finally { setBusy(""); }
  }
  async function removeAccount() {
    setBusy("delete"); setNote(null);
    try { await api.deleteMyAccount(pw); endSession("Your account was deleted."); }
    catch (e) { say(false, e.message); setBusy(""); }
  }
  async function removeWorkspace() {
    setBusy("delete"); setNote(null);
    try {
      await api.deleteWorkspace(current.id, pw, typed);
      close(); say(true, "The workspace and everything in it was deleted.");
      await ws.refresh();
    } catch (e) { say(false, e.message); } finally { setBusy(""); }
  }

  return (
    <div className="card" data-testid="data-rights">
      <h2>Your data</h2>
      <p className="hint">Download a copy of what we hold about you, or delete it. See the <a href="/privacy" target="_blank" rel="noopener noreferrer">Privacy Policy</a>.</p>
      {note && <div className={`msg ${note.ok ? "ok" : "err"}`} role={note.ok ? "status" : "alert"} data-testid="data-note">{note.text}</div>}
      <div className="acts">
        <button className="btn-s" disabled={!!busy} onClick={() => download("account")}>{busy === "account" ? "Preparing…" : "Download my data"}</button>
        <button className="btn-s danger" disabled={!!busy} onClick={() => (panel === "account" ? close() : (close(), setPanel("account")))}>Delete my account…</button>
      </div>
      {panel === "account" && (
        <div className="msg warn" data-testid="account-delete-panel" style={{ marginTop: 12 }}>
          <strong>This cannot be undone.</strong> Your sign-in is closed everywhere, your email, name and password are removed, and your private notes and sign-in records are deleted.
          Notes you added to a workspace stay with that workspace, and its history will show you as a former team member. If you are the only owner of a workspace, hand it over or delete it first.
          <label className="f" htmlFor="del-pw">Your password</label>
          <PasswordInput inputId="del-pw" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" />
          <div className="acts" style={{ marginTop: 10 }}>
            <button className="btn-s danger" disabled={!accountDeleteReady(pw) || !!busy} onClick={removeAccount}>{busy === "delete" ? "Deleting…" : "Delete my account for good"}</button>
            <button className="btn-s" onClick={close}>Cancel</button>
          </div>
        </div>)}

      {isOwner && current && (<>
        <h2 style={{ marginTop: 22 }}>Workspace data: {current.name}</h2>
        <p className="hint">Only owners can do this. The download lists connections without their secrets and leaves out people's private notes.</p>
        <div className="acts">
          <button className="btn-s" disabled={!!busy} onClick={() => download("workspace")}>{busy === "workspace" ? "Preparing…" : "Download workspace data"}</button>
          <button className="btn-s danger" disabled={!!busy} onClick={() => (panel === "workspace" ? close() : (close(), setPanel("workspace")))}>Delete this workspace…</button>
        </div>
        {panel === "workspace" && (
          <div className="msg warn" data-testid="workspace-delete-panel" style={{ marginTop: 12 }}>
            <strong>This deletes {current.name} for everyone and cannot be undone.</strong> All its connections, notes, plans, approvals, recurring tasks and activity are erased, and every member loses access.
            <label className="f" htmlFor="del-name">Type the workspace name to confirm</label>
            <input id="del-name" className="auth-input" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
            <label className="f" htmlFor="del-ws-pw">Your password</label>
            <PasswordInput inputId="del-ws-pw" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" />
            <div className="acts" style={{ marginTop: 10 }}>
              <button className="btn-s danger" disabled={!workspaceDeleteReady(current.name, typed, pw) || !!busy} onClick={removeWorkspace}>{busy === "delete" ? "Deleting…" : "Delete workspace for good"}</button>
              <button className="btn-s" onClick={close}>Cancel</button>
            </div>
          </div>)}
      </>)}
    </div>
  );
}
