import { useEffect, useState } from "react";
import { api } from "./api";
// Display helpers for the Team page and for showing real names. The server enforces every rule (who may grant or change
// which role, and that a workspace keeps one owner); this only decides which controls to show.
export const ROLE_ORDER = ["owner", "admin", "member", "viewer"];
export const ROLE_LABELS = { owner: "Owner", admin: "Admin", member: "Member", viewer: "Viewer" };
export const ROLE_HELP = {
  owner: "Full control of the workspace. A workspace always keeps at least one owner.",
  admin: "Manages the team, connections, approvals and rules, and can see activity and monitoring.",
  member: "Uses the AI day to day: gives goals, runs plans and adds notes. Cannot approve risky actions or change connections.",
  viewer: "Can look but not change anything or ask the AI to do work.",
};
const RANK = { viewer: 0, member: 1, admin: 2, owner: 3 };

// Roles this person may give: up to their own rank, never above it.
export const assignableRoles = (myRole) => (RANK[myRole] === undefined ? [] : ROLE_ORDER.filter((r) => RANK[r] <= RANK[myRole]));
// A person may change or remove someone at or below their own rank, never themselves (so nobody locks themselves out by mistake).
export const canManage = (myRole, targetRole, isSelf) => !isSelf && RANK[myRole] !== undefined && RANK[targetRole] !== undefined && RANK[myRole] >= RANK[targetRole];

export const memberName = (m) => (m && (m.full_name || m.email)) || "Unknown";

// "You", a teammate's name, or a fixed phrase. `members` is null when the list could not be loaded.
export function whoLabel(id, members, meId, selfWord = "You") {
  if (!id) return "—";
  if (id === "system") return "The system";
  if (meId && id === meId) return selfWord;
  if (!members) return "A team member";
  const m = members.find((x) => x.user_id === id);
  return m ? memberName(m) : "A former team member";
}

// "A team member" -> "a team member", for use in the middle of a sentence.
export const inSentence = (label) => (label.startsWith("A ") ? `a${label.slice(1)}` : label);

// Plain sentences for the errors the member endpoints can return.
export function memberErrorText(err, action) {
  const status = err && err.status;
  if (action === "add" && status === 404) return "We could not find an account with that email. They need to create an account first, then you can add them here.";
  if (action === "add" && status === 409) return "That person is already on the team.";
  if (action !== "add" && status === 404) return "That person is no longer on the team. Refresh the page.";
  return (err && err.message) || "That did not work. Please try again.";
}

// Loads the team once per workspace so other pages can show names. Resolves to [] (not null) never: null means "could not load".
export function useMemberNames(wsId) {
  const [members, setMembers] = useState(null);
  useEffect(() => {
    if (!wsId) return undefined;
    let live = true; setMembers(null);
    api.members(wsId).then((m) => live && setMembers(m)).catch(() => live && setMembers(null));
    return () => { live = false; };
  }, [wsId]);
  return members;
}
