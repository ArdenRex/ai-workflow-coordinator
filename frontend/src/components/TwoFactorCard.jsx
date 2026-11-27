import { useEffect, useState } from "react";
import { api } from "../api";

// C16: turn two-factor sign-in on or off, and make new backup codes. Starting, turning off and renewing all need the current password.
const groups = (s) => (s || "").replace(/(.{4})/g, "$1 ").trim();

export default function TwoFactorCard() {
  const [st, setSt] = useState(null);            // { enabled, pending, backup_codes_remaining } | "error"
  const [step, setStep] = useState("idle");      // idle | password | code | codes | manage
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState(null);      // { secret, otpauth_uri }
  const [codes, setCodes] = useState([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ ok: true, text: "" });

  const load = () => api.mfaStatus().then(setSt).catch(() => setSt("error"));
  useEffect(() => { load(); }, []);

  const run = async (fn) => {
    setBusy(true); setMsg({ ok: true, text: "" });
    try { await fn(); } catch (err) { setMsg({ ok: false, text: err.message || "Something went wrong." }); } finally { setBusy(false); }
  };
  const reset = () => { setStep("idle"); setPassword(""); setCode(""); setSetup(null); };

  if (st === "error") return <div className="card"><h2>Two-factor sign-in</h2><div className="msg err" role="alert">Could not load your two-factor settings.</div></div>;
  if (!st) return <div className="card"><h2>Two-factor sign-in</h2><p className="hint">Loading…</p></div>;

  return (
    <div className="card" data-testid="two-factor">
      <h2>Two-factor sign-in</h2>
      {msg.text && <div className={`msg ${msg.ok ? "" : "err"}`} role={msg.ok ? "status" : "alert"}>{msg.text}</div>}

      {step === "codes" && (<>
        <p className="hint"><b>Save these backup codes now.</b> Each works once if you lose your phone. They are shown only this time.</p>
        <pre data-testid="backup-codes" style={{ userSelect: "all" }}>{codes.join("\n")}</pre>
        <button type="button" className="btn" style={{ width: "auto", padding: "10px 18px" }} onClick={() => { setCodes([]); reset(); load(); }}>I have saved them</button>
      </>)}

      {step !== "codes" && !st.enabled && step === "idle" && (<>
        <p className="hint">Add a second step to sign-in with an authenticator app such as Google Authenticator, Microsoft Authenticator or 1Password.</p>
        <button type="button" className="btn" style={{ width: "auto", padding: "10px 18px" }} onClick={() => setStep("password")}>Turn on two-factor sign-in</button>
      </>)}

      {step === "password" && (<>
        <p className="hint">Confirm your password to start.</p>
        <label className="f" htmlFor="mfa-pw">Current password</label>
        <input id="mfa-pw" className="auth-input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <button type="button" className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={busy || !password}
          onClick={() => run(async () => { setSetup(await api.mfaSetup(password)); setPassword(""); setStep("code"); })}>{busy ? "Please wait…" : "Continue"}</button>{" "}
        <button type="button" className="btn-s" onClick={reset}>Cancel</button>
      </>)}

      {step === "code" && setup && (<>
        <p className="hint">1. In your authenticator app add an account and enter this key (or open the link on your phone):</p>
        <p><code data-testid="mfa-secret">{groups(setup.secret)}</code></p>
        <p className="hint"><a href={setup.otpauth_uri}>Open in authenticator app</a></p>
        <p className="hint">2. Enter the 6-digit code it shows:</p>
        <label className="f" htmlFor="mfa-first">Code</label>
        <input id="mfa-first" className="auth-input" inputMode="numeric" autoComplete="one-time-code" maxLength={8} value={code} onChange={(e) => setCode(e.target.value)} />
        <button type="button" className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={busy || !code.trim()}
          onClick={() => run(async () => { const r = await api.mfaEnable(code.trim()); setCodes(r.backup_codes || []); setCode(""); setSetup(null); setStep("codes"); })}>{busy ? "Please wait…" : "Confirm and turn on"}</button>{" "}
        <button type="button" className="btn-s" onClick={reset}>Cancel</button>
      </>)}

      {step !== "codes" && st.enabled && (<>
        <p className="hint" role="status">Two-factor sign-in is <b>on</b>. Backup codes left: {st.backup_codes_remaining}.</p>
        {step === "idle" && <button type="button" className="btn-s" onClick={() => setStep("manage")}>Turn off or make new backup codes</button>}
        {step === "manage" && (<>
          <p className="hint">Confirm with your password and a code from your app (or a backup code).</p>
          <label className="f" htmlFor="mfa-pw2">Current password</label>
          <input id="mfa-pw2" className="auth-input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <label className="f" htmlFor="mfa-code2">Code</label>
          <input id="mfa-code2" className="auth-input" autoComplete="one-time-code" maxLength={32} value={code} onChange={(e) => setCode(e.target.value)} />
          <button type="button" className="btn" style={{ width: "auto", padding: "10px 18px" }} disabled={busy || !password || !code.trim()}
            onClick={() => run(async () => { const r = await api.mfaBackupCodes(password, code.trim()); setCodes(r.backup_codes || []); setPassword(""); setCode(""); setStep("codes"); })}>New backup codes</button>{" "}
          <button type="button" className="btn-s" disabled={busy || !password || !code.trim()}
            onClick={() => run(async () => { await api.mfaDisable(password, code.trim()); reset(); setMsg({ ok: true, text: "Two-factor sign-in is off." }); await load(); })}>Turn off two-factor</button>{" "}
          <button type="button" className="btn-s" onClick={reset}>Cancel</button>
        </>)}
      </>)}
    </div>
  );
}
