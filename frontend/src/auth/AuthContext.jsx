import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, clearSession, loadSession, saveSession, setUnauthorizedHandler } from "../api";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [remember, setRemember] = useState(false);
  const [booting, setBooting] = useState(() => !!loadSession());
  const [notice, setNotice] = useState("");

  const drop = useCallback((message = "") => { clearSession(); setUser(null); setNotice(message); }, []);

  useEffect(() => { setUnauthorizedHandler(() => drop("Your session has ended. Please sign in again.")); }, [drop]);

  useEffect(() => { // resume a stored session (remembered, or same tab)
    const s = loadSession();
    if (!s) { setBooting(false); return; }
    setRemember(s.remember);
    api.me().then(setUser).catch(() => {}).finally(() => setBooting(false));
  }, []);

  const finish = useCallback(async (t, rememberMe) => {
    saveSession(t.access_token, t.expires_in, rememberMe);
    setRemember(!!rememberMe);
    setNotice("");
    setUser(await api.me());
  }, []);

  // C16: with two-factor on, the password step returns a challenge instead of a session. Returns { mfaToken } then; the caller asks for the code.
  const signIn = useCallback(async (email, password, rememberMe) => {
    const t = await api.login(email, password, rememberMe);
    if (t.mfa_required) return { mfaToken: t.mfa_token };
    await finish(t, rememberMe);
    return {};
  }, [finish]);

  const signInWithCode = useCallback(async (mfaToken, code, rememberMe) => {
    await finish(await api.loginMfa(mfaToken, code), rememberMe);
  }, [finish]);

  const signUp = useCallback(async (email, password, fullName, rememberMe) => {
    await api.register(email, password, fullName);
    await signIn(email, password, rememberMe);
  }, [signIn]);

  const signOut = useCallback(async () => {
    try { await api.logout(); } catch (_) { /* clear locally even if the server cannot be reached */ }
    drop("");
  }, [drop]);

  const replaceToken = useCallback((t, rememberMe) => { saveSession(t.access_token, t.expires_in, rememberMe); setRemember(!!rememberMe); }, []);

  const endSession = drop;   // B2: end the local session without calling the server (used after the account is deleted)
  const value = useMemo(() => ({ user, remember, booting, notice, signIn, signInWithCode, signUp, signOut, replaceToken, endSession }),
    [user, remember, booting, notice, signIn, signInWithCode, signUp, signOut, replaceToken, endSession]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
