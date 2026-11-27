import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth/AuthContext";
import { useWorkspace } from "../auth/WorkspaceContext";
import PageHelp from "../components/PageHelp";
import { inviteErrorText } from "../emailLinks";
import { assignableRoles, canManage, memberErrorText, memberName, ROLE_HELP, ROLE_LABELS, ROLE_ORDER } from "../team";

function AddMember({ wsId, myRole, onAdded }) {
  const [email, setEmail] = useState(""); const [role, setRole] = useState("member");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [ok, setOk] = useState("");
  const roles = assignableRoles(myRole);
  async function submit(e) {
    e.preventDefault(); setBusy(true); setErr(""); setOk("");
    try { const m = await api.addMember(wsId, email.trim(), role); setOk(`${memberName(m)} was added as ${ROLE_LABELS[m.role] || m.role}.`); setEmail(""); onAdded(); }
    catch (x) { setErr(memberErrorText(x, "add")); } finally { setBusy(false); }
  }
  return (
    <form className="card" onSubmit={submit}>
      <h2>Add someone</h2>
      <p className="hint">If email invitations are not set up, ask them to sign up first, then enter the email they used.</p>
      <label className="f" htmlFor="m-email">Email</label>
      <input id="m-email" className="auth-input" type="email" autoComplete="off" value={email} maxLength={320} onChange={(e) => setEmail(e.target.value)} />
      <label className="f" htmlFor="m-role">Role</label>
      <select id="m-role" className="auth-input" value={role} onChange={(e) => setRole(e.target.value)}>
        {roles.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
      </select>
      <p className="hint">{ROLE_HELP[role]}</p>
      {err && <div className="msg err" role="alert">{err}</div>}
      {ok && <div className="msg ok" role="status">{ok}</div>}
      <button className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={busy || !email.trim()}>{busy ? "Adding…" : "Add to team"}</button>
    </form>
  );
}

function Invitations({ wsId, myRole }) {
  const [email, setEmail] = useState(""); const [role, setRole] = useState("member");
  const [list, setList] = useState(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [ok, setOk] = useState("");
  const roles = assignableRoles(myRole);
  const load = useCallback(() => api.invites(wsId).then(setList).catch(() => setList([])), [wsId]);
  useEffect(() => { load(); }, [load]);
  async function send(e) {
    e.preventDefault(); setBusy(true); setErr(""); setOk("");
    try { const i = await api.createInvite(wsId, email.trim(), role); setOk(`An invitation was emailed to ${i.email}.`); setEmail(""); load(); }
    catch (x) { setErr(inviteErrorText(x)); } finally { setBusy(false); }
  }
  async function revoke(i) {
    setErr(""); setOk("");
    try { await api.revokeInvite(wsId, i.id); load(); } catch (x) { setErr(inviteErrorText(x)); }
  }
  return (
    <form className="card" onSubmit={send}>
      <h2>Invite by email</h2>
      <p className="hint">They get a link that works once. They must sign in (or sign up) with this same address and confirm it before they can join.</p>
      <label className="f" htmlFor="i-email">Email</label>
      <input id="i-email" className="auth-input" type="email" autoComplete="off" value={email} maxLength={320} onChange={(e) => setEmail(e.target.value)} />
      <label className="f" htmlFor="i-role">Role</label>
      <select id="i-role" className="auth-input" value={role} onChange={(e) => setRole(e.target.value)}>
        {roles.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
      </select>
      {err && <div className="msg err" role="alert">{err}</div>}
      {ok && <div className="msg ok" role="status">{ok}</div>}
      <button className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={busy || !email.trim()}>{busy ? "Sending…" : "Send invitation"}</button>
      {list && list.length > 0 && (<>
        <h3 style={{ marginTop: 16 }}>Waiting to be accepted</h3>
        <table className="t"><tbody>{list.map((i) => (
          <tr key={i.id} data-testid="invite"><td>{i.email}<div className="hint">{ROLE_LABELS[i.role] || i.role}</div></td>
            <td><button type="button" className="btn-s danger" onClick={() => revoke(i)}>Revoke</button></td></tr>))}</tbody></table>
      </>)}
    </form>
  );
}

export default function TeamPage() {
  const { current, can } = useWorkspace();
  const { user } = useAuth();
  const [members, setMembers] = useState(null); const [err, setErr] = useState(""); const [busyId, setBusyId] = useState(""); const [rowErr, setRowErr] = useState("");
  const wsId = current.id; const manage = can("member:manage"); const myRole = current.role;
  const load = useCallback(() => api.members(wsId).then((m) => { setMembers(m); setErr(""); }).catch((e) => setErr(e.message)), [wsId]);
  useEffect(() => { setMembers(null); load(); }, [load]);

  async function change(m, role) {
    if (role === m.role) return;
    if (role === "owner" && !window.confirm(`Make ${memberName(m)} an owner? Owners have full control of ${current.name}.`)) return;
    setBusyId(m.user_id); setRowErr("");
    try { await api.changeRole(wsId, m.user_id, role); } catch (x) { setRowErr(memberErrorText(x, "change")); } finally { setBusyId(""); load(); }
  }
  async function remove(m) {
    if (!window.confirm(`Remove ${memberName(m)} from ${current.name}? They lose access to this workspace right away. You can add them back later.`)) return;
    setBusyId(m.user_id); setRowErr("");
    try { await api.removeMember(wsId, m.user_id); } catch (x) { setRowErr(memberErrorText(x, "remove")); } finally { setBusyId(""); load(); }
  }

  return (
    <>
      <h1>Team</h1>
      <PageHelp id="team" />
      <p style={{ color: "var(--text-2)" }}>People in <strong>{current.name}</strong>.</p>
      {err && !members && <div className="msg err" role="alert">{err}</div>}
      {!members && !err && <p className="hint">Loading…</p>}
      {members && (
        <div className="card">
          <table className="t"><thead><tr><th>Person</th><th>Role</th>{manage && <th />}</tr></thead>
            <tbody>{members.map((m) => {
              const self = !!user && m.user_id === user.id; const editable = manage && canManage(myRole, m.role, self);
              return (
                <tr key={m.user_id} data-testid="member">
                  <td>{memberName(m)}{self && <span className="hint"> (you)</span>}{m.full_name && <div className="hint">{m.email}</div>}</td>
                  <td>{editable
                    ? <select aria-label={`Role for ${memberName(m)}`} className="auth-input" style={{ width: "auto" }} value={m.role} disabled={busyId === m.user_id} onChange={(e) => change(m, e.target.value)}>
                        {assignableRoles(myRole).map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}</select>
                    : <span title={ROLE_HELP[m.role]}>{ROLE_LABELS[m.role] || m.role}</span>}</td>
                  {manage && <td>{editable && <button className="btn-s danger" disabled={busyId === m.user_id} onClick={() => remove(m)}>Remove</button>}</td>}
                </tr>);
            })}</tbody></table>
          {rowErr && <div className="msg err" role="alert">{rowErr}</div>}
          {manage && <p className="hint" style={{ marginTop: 8 }}>You can give roles up to your own, and change people at or below your role. You cannot change your own role here.</p>}
        </div>)}
      {manage && <Invitations wsId={wsId} myRole={myRole} />}
      {manage && <AddMember wsId={wsId} myRole={myRole} onAdded={load} />}
      <div className="card">
        <h2>What each role can do</h2>
        <table className="t"><tbody>{ROLE_ORDER.map((r) => <tr key={r}><th>{ROLE_LABELS[r]}</th><td>{ROLE_HELP[r]}</td></tr>)}</tbody></table>
      </div>
    </>
  );
}
