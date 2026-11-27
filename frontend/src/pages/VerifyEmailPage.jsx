import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { readLinkToken, stripHash } from "../emailLinks";

// B6d: public page opened from the confirmation email. One click is all it takes: the link is used once, then removed from the address bar.
export default function VerifyEmailPage() {
  const [token] = useState(() => readLinkToken(window.location.hash));
  const [state, setState] = useState(token ? "working" : "missing");
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    stripHash();
    if (!token || started.current) return;
    started.current = true;
    api.verifyEmail(token).then(() => setState("done")).catch((e) => { setError(e.message || "Something went wrong."); setState("failed"); });
  }, [token]);

  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <div className="brand">ACEDEN AI OS</div>
        <h1>Confirm your email</h1>
        {state === "working" && <p className="hint" role="status">Confirming…</p>}
        {state === "done" && <div className="msg ok" role="status">Your email address is confirmed. Thank you.</div>}
        {state === "failed" && <div className="msg err" role="alert">{error} Sign in and ask for a new confirmation link from the Account page.</div>}
        {state === "missing" && <div className="msg err" role="alert">This confirmation link is not complete. Open the link from your email again, or ask for a new one from the Account page.</div>}
        {state !== "working" && <a className="btn" href="/" style={{ textAlign: "center", textDecoration: "none" }}>{state === "done" ? "Continue" : "Back to sign in"}</a>}
      </div>
    </div>
  );
}
