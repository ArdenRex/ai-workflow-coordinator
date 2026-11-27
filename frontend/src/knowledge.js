// A6: the Knowledge screen. Pure helpers: no network, no storage. Visibility, permissions and limits are the server's; this only words things.
export const MAX_TITLE = 120, MAX_CONTENT = 4000, MAX_DOC_CHARS = 200000;
export const KIND_LABELS = { knowledge: "Company knowledge", operational: "Ongoing work", preference: "My preference", short_term: "Short-term note" };
export const KIND_HELP = { knowledge: "Facts about your company the AI may rely on. Admins only.", operational: "Notes about work in progress that everyone in the workspace can read.", preference: "Only you can see this. It tells the AI how you like things done." };
export const FRESH_LABELS = { fresh: "Current", aging: "Getting old", stale: "May be out of date", expired: "Expired" };
export const FRESH_TONES = { fresh: "ok", aging: "warn", stale: "bad", expired: "off" };
const DAY = 86400;

// Kinds this person may add: knowledge needs admin rights, a preference is private to them.
export const addableKinds = (canManage) => (canManage ? ["knowledge", "operational", "preference"] : ["operational", "preference"]);

// Where did the AI learn this? `nameOf(userId)` turns a user id into a name.
export function sourceText(source, nameOf) {
  const s = source || {};
  if (s.kind === "user") return `Added by ${nameOf ? nameOf(s.ref) : "a team member"}`;
  if (s.kind === "document") return `From the document "${s.label || s.ref}"`;
  if (s.kind === "connector") return `Read from a connected system${s.label ? ` (${s.label})` : ""}`;
  if (s.kind === "agent") return "Suggested by an AI agent";
  if (s.kind === "system") return "Recorded by the system";
  return "Unknown source";
}

// "Forget after N days": empty means keep until removed. Returns seconds or null; undefined when the input is not valid.
export function ttlFromDays(text) {
  const t = String(text || "").trim();
  if (t === "") return null;
  if (!/^\d+$/.test(t) || Number(t) < 1 || Number(t) > 3650) return undefined;
  return Number(t) * DAY;
}

export function validateNote({ title, content, days }) {
  const p = [];
  if (!String(title || "").trim()) p.push("Give it a short title.");
  else if (title.length > MAX_TITLE) p.push(`The title can have at most ${MAX_TITLE} characters.`);
  if (!String(content || "").trim()) p.push("Write what the AI should know.");
  else if (content.length > MAX_CONTENT) p.push(`The text can have at most ${MAX_CONTENT} characters. For longer text, add a document instead.`);
  if (ttlFromDays(days) === undefined) p.push("Days must be a whole number from 1 to 3650, or empty to keep it until you remove it.");
  return p;
}

// Document ids must match ^[a-z0-9][a-z0-9_.-]{0,63}$. Built from the title plus a short random part so two documents never collide by accident.
export function documentId(title, rand = Math.random()) {
  const slug = String(title || "").toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "document";
  return `${slug}-${Math.floor(rand * 36 ** 4).toString(36).padStart(4, "0")}`;
}

export function validateDocument({ title, text }) {
  const p = [];
  if (!String(title || "").trim()) p.push("Give the document a short title.");
  else if (title.length > 100) p.push("The document title can have at most 100 characters.");
  if (!String(text || "").trim()) p.push("Paste the document text.");
  else if (text.length > MAX_DOC_CHARS) p.push(`The text can have at most ${MAX_DOC_CHARS.toLocaleString("en-US")} characters. Split it into several documents.`);
  return p;
}

export const INGEST_TEXT = { created: "Document added.", updated: "Document updated.", unchanged: "Nothing changed: this document was already saved.", refreshed: "Document refreshed." };
