// Plain-language wording for what the AI does. Pure functions; unknown ids fall back to a readable name, never a crash.
const VERBS = { list: "look through", get: "open", read: "review", create: "create", update: "update", delete: "delete", send: "send", draft: "draft", cancel: "cancel", schedule: "schedule" };
// [singular, plural] with the article that reads naturally after the verb.
const NOUNS = {
  email: ["an email", "your emails"], "email.message": ["an email", "your emails"],
  "calendar.event": ["a calendar event", "your calendar events"], "calendar.meeting": ["a meeting", "your meetings"],
  "crm.lead": ["a lead", "your leads"], "sales.opportunity": ["a sales opportunity", "your sales opportunities"],
  "project.task": ["a task", "your tasks"], "project.project": ["a project", "your projects"], project: ["a project", "your projects"],
  "aceden.task": ["an Aceden task", "your Aceden tasks"], "chat.message": ["a chat message", "your chat messages"],
};
const EXACT = {
  "insight.attention.read": "review what needs your attention", "insight.changes.read": "review what changed",
  "insight.meetings.read": "review your upcoming meetings", "system.ping": "check that the system is running",
};
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
export const rawName = (id) => String(id || "").replace(/[._]/g, " ").trim();

// "email.message.list" -> "look through your emails"; null when the id is not understood.
export function actionPhrase(toolId) {
  const id = String(toolId || "");
  if (EXACT[id]) return EXACT[id];
  const parts = id.split(".");
  const verb = VERBS[parts[parts.length - 1]], noun = NOUNS[parts.slice(0, -1).join(".")];
  if (!verb || !noun) return null;
  return `${verb} ${parts[parts.length - 1] === "list" ? noun[1] : noun[0]}`;
}
export const actionTitle = (toolId) => { const p = actionPhrase(toolId); return p ? cap(p) : cap(rawName(toolId)) || "An action"; };
export const approvalSentence = (toolId) => { const p = actionPhrase(toolId); return p ? `The AI wants to ${p}.` : `The AI wants to run this action: ${rawName(toolId)}.`; };

// "to_address" -> "To address"
export const fieldLabel = (key) => cap(String(key || "").replace(/_/g, " "));

export const RISK_HELP = { low: "Only reads or prepares information.", medium: "Makes a change that can be undone or corrected.", high: "Hard to undo or affects customers, money or data. Review carefully." };

// Short "what is this page?" text, shown on each page.
export const PAGE_HELP = {
  connections: "Connections are the tools your business already uses, such as email or chat. The AI can only see what you connect here.",
  goals: "Type what you want done in plain words. The AI proposes a plan first. Nothing happens until you approve it.",
  approvals: "When the AI wants to do something risky, it stops and asks you here. You can approve or reject each request.",
  team: "The people who can use this workspace and what each of them may do. Add someone who already has an account, or change their role.",
  policy: "Decide how much the AI may do on its own, how many actions it may run, and who approves risky ones. Rules only make the AI more careful.",
  knowledge: "What the AI knows about your business and where it learned it. Add notes or documents, search them, and remove anything that is wrong or out of date.",
  recurring: "Have the AI do a ready-made task again and again, such as reviewing what changed every week. Anything risky still waits for your approval.",
  billing: "Your plan, what it includes and how to change it. Only the owner can change the plan or the payment method.",
  usage: "How much AI this workspace has used this month, and a limit you can set so costs never surprise you. Counts only: nothing you type is stored here.",
  monitoring: "A summary of how the AI is doing: what finished, what is waiting for you and what needs attention.",
};
