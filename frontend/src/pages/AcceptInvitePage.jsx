import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth/AuthContext";
import { readLinkToken, stripHash } from "../emailLinks";
import { ROLE_LABELS } from "../team";

// B6d: opened from the invitation email. Needs a signed-in account with the invited address (the sign-in page shows first; the link's
// fragment survives it). The server checks the address, that it is confirmed, and that the invitation is still valid.
export default function AcceptInvitePage() {
  const { user, signOut } = useAuth();
  const [token] = useState(() => readLinkToken(window.location.hash));
  const [offer, setOffer] = useState(null);            // { workspace_name, role }
  const [state, setState] = useState(token ? "loading" : "missing");   // loading | offer | unconfirmed | invalid | joined | missing
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false); const [sent, setSent] = useState("");
  const asked = useRef(false);

  const look = useCallback(() => {
    setState("loading"); setError("");
    api.previewInvite(token)
      .then((o) => { setOffer(o); setState("offer"); })
      .catch((e) => {
        if (e.status === 403) { setState("unconfirmed"); return; }          // keep the link: they can confirm, then try again
        stripHash(); setError(e.message || "This invitation cannot be used."); setState("invalid");
      });
  }, [token]);
  useEffect(() => { if (token && !asked.current) { asked.current = true; look(); } }, [token, look]);

  async function accept() {
    setBusy(true); setError("");
    try { await api.acceptInvite(token); stripHash(); setState("joined"); }
    catch (e) { if (e.status === 403) setState("unconfirmed"); else { stripHash(); setError(e.message || "This invitation cannot be used."); setState("invalid"); } }
    finally { setBusy(false); }
  }
  async function sendLink() {
    setBusy(true); setSent("");
    try { const r = await api.requestEmailVerification(); setSent(r.detail || "A confirmation email is on its way."); }
    catch (e) { setSent(e.message || "Could not send the email."); }
    finally { setBusy(false); }
  }

  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <div className="brand">ACEDEN AI OS</div>
        <h1>Team invitation</h1>
        <p className="hint">Signed in as {user && user.email}. <button type="button" className="btn-s" onClick={() => signOut()}>Not you? Sign out</button></p>
        {state === "loading" && <p className="hint" role="status">Checking the invitation…</p>}
        {state === "missing" && <div className="msg err" role="alert">This invitation link is not complete. Open the link from your email again.</div>}
        {state === "invalid" && <div className="msg err" role="alert">{error} Make sure you are signed in with the address the invitation was sent to, or ask for a new invitation.</div>}
        {state === "unconfirmed" && (<>
          <div className="msg err" role="alert">Confirm your email address first, then come back to this page and try again.</div>
          {sent && <div className="msg ok" role="status">{sent}</div>}
          <button className="btn" disabled={busy} onClick={sendLink}>Send me a confirmation link</button>
          <button className="btn-s" style={{ marginTop: 8 }} onClick={look}>I confirmed it, try again</button>
        </>)}
        {state === "offer" && offer && (<>
          <p>You were invited to join <strong>{offer.workspace_name}</strong> as <strong>{ROLE_LABELS[offer.role] || offer.role}</strong>.</p>
          <button className="btn" disabled={busy} onClick={accept}>{busy ? "Please wait…" : "Join workspace"}</button>
        </>)}
        {state === "joined" && (<>
          <div className="msg ok" role="status">You joined {offer ? offer.workspace_name : "the workspace"}.</div>
          <button className="btn" onClick={() => window.location.assign("/")}>Open workspace</button>
        </>)}
        {(state === "missing" || state === "invalid") && <a className="btn" href="/" style={{ textAlign: "center", textDecoration: "none", marginTop: 8 }}>Back to the app</a>}
      </div>
    </div>
  );
}
