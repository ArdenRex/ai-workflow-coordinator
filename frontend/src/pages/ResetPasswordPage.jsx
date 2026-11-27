import { useEffect, useState } from "react";
import { api, clearSession } from "../api";
import PasswordInput from "../components/PasswordInput";
import { readResetToken, resetProblem } from "../passwordReset";

// B5: public page opened from the emailed link. The token is read once from the URL fragment, then removed from the address bar.
export default function ResetPasswordPage() {
  const [token] = useState(() => readResetToken(window.location.hash));
  const [pw, setPw] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => { if (window.location.hash) window.history.replaceState({}, "", window.location.pathname); }, []);

  async function submit(e) {
    e.preventDefault();
    const problem = resetProblem(pw, again);
    if (problem) { setError(problem); return; }
    setError(""); setBusy(true);
    try {
      await api.resetPassword(token, pw);
      clearSession();                                  // every old sign-in was closed by the server
      setDone(true);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally { setBusy(false); }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card" onSubmit={submit} noValidate>
        <div className="brand">ACEDEN AI OS</div>
        <h1>Choose a new password</h1>
        {done ? (<>
          <div className="msg ok" role="status">Your password was changed. You were signed out everywhere.</div>
          <a className="btn" href="/" style={{ textAlign: "center", textDecoration: "none" }}>Sign in</a>
        </>) : !token ? (<>
          <div className="msg err" role="alert">This reset link is not complete. Open the link from your email again, or request a new one.</div>
          <a className="btn" href="/" style={{ textAlign: "center", textDecoration: "none" }}>Back to sign in</a>
        </>) : (<>
          <label className="f" htmlFor="npw">New password</label>
          <PasswordInput inputId="npw" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" />
          <div className="hint">At least 10 characters.</div>
          <label className="f" htmlFor="npw2">Repeat the new password</label>
          <PasswordInput inputId="npw2" value={again} onChange={(e) => setAgain(e.target.value)} autoComplete="new-password" />
          {error && <div className="msg err" role="alert">{error}</div>}
          <button className="btn" disabled={busy || !pw || !again}>{busy ? "Please wait…" : "Change password"}</button>
          <p className="hint"><a href="/">Back to sign in</a></p>
        </>)}
      </form>
    </div>
  );
}
