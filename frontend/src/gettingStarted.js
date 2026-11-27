// "Getting started" checklist for Home. Pure logic: which steps exist for this role and which are done.
// A step is only offered when the person's role can actually do it, so nobody is sent to a dead end.
export function buildChecklist({ canConnect, canRun, canRule = false, canInvite = false, hasSystem, hasRule = false, hasGoal, hasTeammate = false }) {
  const steps = [
    { id: "workspace", title: "Name your company", detail: "Your workspace is ready.", done: true },
    {
      id: "system", title: "Connect your first system", done: !!hasSystem, page: "connections",
      cta: canConnect ? "Connect a system" : "",
      detail: canConnect ? "Choose where your work lives, such as email, calendar, chat or CRM, so the AI can see it."
        : "A workspace admin needs to connect a system. Ask them to open Connections.",
    },
  ];
  if (canRule) {
    steps.push({
      id: "rule", title: "Set how much the AI may do", done: !!hasRule, page: "policy", cta: "Review AI rules",
      detail: "Choose how careful the AI should be, and which actions always need your approval. You can change this any time.",
    });
  }
  if (canRun) {
    steps.push({
      id: "goal", title: "Ask the AI for something", done: !!hasGoal, page: "goals", cta: "Try a goal",
      detail: "Describe what you want in your own words. The AI proposes a plan and nothing happens until you say so.",
    });
  }
  if (canInvite) {
    steps.push({
      id: "teammate", title: "Invite a teammate", done: !!hasTeammate, page: "team", cta: "Invite someone",
      detail: "Work is better with a second pair of eyes. Invite a colleague by email and choose what they can do.",
    });
  }
  return steps;
}

export const nextStep = (steps) => steps.find((s) => !s.done) || null;
export const isComplete = (steps) => steps.every((s) => s.done);
export const hiddenKey = (workspaceId) => `aceden_ai_os_gs_hidden_${workspaceId}`; // a workspace id and a flag: not secret
