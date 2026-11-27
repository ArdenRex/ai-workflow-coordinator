// B6d: helpers for the emailed confirmation and invitation links. The token rides in the URL fragment (#token=...), which the browser never
// sends to a server; pages read it once and then remove it from the address bar.
export function readLinkToken(hash) {
  const m = /^#?token=([A-Za-z0-9_-]{20,200})$/.exec(hash || "");
  return m ? m[1] : "";
}

export const stripHash = () => { if (window.location.hash) window.history.replaceState({}, "", window.location.pathname); };

// Plain sentences for the errors the invitation endpoints can return.
export function inviteErrorText(err) {
  const status = err && err.status;
  if (status === 503) return "Invitations by email are not available right now. Ask the person to sign up, then add them directly below.";
  if (status === 429) return (err && err.message) || "An invitation was just sent to that address. Wait a minute before sending another.";
  if (status === 409) return (err && err.message) || "That person is already on the team, or too many invitations are waiting.";
  if (status === 403) return "You cannot invite someone above your own role.";
  return (err && err.message) || "That did not work. Please try again.";
}
