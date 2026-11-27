// B5: small pure helpers for the forgot / reset password screens.

// The emailed link carries the token in the URL fragment (#token=...), which the browser never sends to any server.
export function readResetToken(hash) {
  const m = /^#?token=([A-Za-z0-9_-]{20,200})$/.exec(hash || "");
  return m ? m[1] : "";
}

// Returns a plain sentence when the new password cannot be used, else "".
export function resetProblem(password, confirm) {
  if (!password || password.length < 10) return "Use at least 10 characters.";
  if (password.length > 128) return "Use at most 128 characters.";
  if (!password.trim()) return "The password cannot be blank.";
  if (password !== confirm) return "The two passwords do not match.";
  return "";
}

export const FORGOT_NOTICE = "If that email has an account, a reset link is on its way. Check your inbox and spam folder. The link works once and expires soon.";
