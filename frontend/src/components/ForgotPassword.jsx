import { useState } from "react";
import { api } from "../api";
import { FORGOT_NOTICE } from "../passwordReset";

// B5: asks for the account email and requests a reset link. The answer is the same whether or not the address has an account.
export default function ForgotPassword({ initialEmail = "", onBack }) {
  const [email, setEmail] = useState(initialEmail);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError(""); setBusy(true);
    try { await api.forgotPassword(email.trim()); setSent(true); }
    catch (err) { setError(err.message || "Something went wrong."); }
    finally { setBusy(false); }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card" onSubmit={submit} noValidate>
        <div className="brand">ACEDEN AI OS</div>
        <h1>Reset your password</h1>
        <p className="sub">Enter your account email and we will send you a link to choose a new password.</p>
        {sent ? <div className="msg ok" role="status">{FORGOT_NOTICE}</div> : (<>
          <label className="f" htmlFor="femail">Email</label>
          <input id="femail" className="auth-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
          {error && <div className="msg err" role="alert">{error}</div>}
          <button className="btn" disabled={busy || !email.trim()}>{busy ? "Please wait…" : "Send reset link"}</button>
        </>)}
        <p className="hint"><a href="/" onClick={(e) => { e.preventDefault(); onBack(); }}>Back to sign in</a></p>
      </form>
    </div>
  );
}
