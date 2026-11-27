import { useState } from "react";
import { useAuth } from "../auth/AuthContext";
import { useWorkspace } from "../auth/WorkspaceContext";
import NotificationBell, { useNotifications } from "./NotificationBell";
import { hasPermission } from "../permissions";
import { waitingCount } from "../notifications";

const ITEMS = [{ id: "home", label: "Home" }, { id: "connections", label: "Connections" }, { id: "goals", label: "Goals & plans" },
  { id: "approvals", label: "Approvals" }, { id: "recurring", label: "Recurring tasks", perm: "agent:run" }, { id: "knowledge", label: "Knowledge", perm: "memory:read" }, { id: "team", label: "Team" }, { id: "policy", label: "AI rules", perm: "policy:read" }, { id: "monitoring", label: "Monitoring" }, { id: "usage", label: "AI usage", perm: "audit:read" }, { id: "billing", label: "Billing", perm: "workspace:update" }, { id: "account", label: "Account" }];

export default function Shell({ page, onNavigate, children }) {
  const { user, signOut } = useAuth();
  const { list, current, select } = useWorkspace();
  const notes = useNotifications(current ? current.id : null, user.id, current ? current.permissions : []);
  const waiting = waitingCount(notes.items);
  const [menu, setMenu] = useState(false);   // phones only: the sidebar is a menu under the top bar
  const go = (id) => { setMenu(false); onNavigate(id); };
  return (
    <div className="shell">
      <header className="topbar">
        <span className="brand">ACEDEN AI OS</span>
        <button className="menu-btn" aria-expanded={menu} aria-controls="main-nav" onClick={() => setMenu(!menu)}>{menu ? "Close" : "Menu"}{!menu && waiting > 0 ? ` (${waiting})` : ""}</button>
      </header>
      <nav id="main-nav" className={`side${menu ? " open" : ""}`} aria-label="Main">
        <div className="brand">ACEDEN AI OS</div>
        {list && list.length > 0 && (<div className="ws-pick"><select aria-label="Workspace" value={current ? current.id : ""} onChange={(e) => select(e.target.value)}>
          {list.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select></div>)}
        {ITEMS.filter((it) => !it.perm || hasPermission(current && current.permissions, it.perm)).map((it) => (
          <button key={it.id} className="nav" disabled={it.soon || (!current && it.id !== "account" && it.id !== "home")} aria-current={page === it.id ? "page" : undefined} onClick={() => go(it.id)}>
            {it.label}{it.soon && <span className="soon">Soon</span>}{it.id === "approvals" && waiting > 0 && <span className="badge" title="Approvals waiting for you">{waiting}</span>}
          </button>))}
        {current && <NotificationBell n={notes} onNavigate={go} />}
        <div className="grow" />
        <div className="who">{user.email}</div>
        <button className="nav" onClick={signOut} title="Ends your session on every device">Sign out</button>
        <div className="hint legal-links"><a href="/terms">Terms</a> · <a href="/privacy">Privacy</a></div>
      </nav>
      <main className="main">
        {user.email_confirmation_required && page !== "account" && (
          <div className="msg" role="status" data-testid="confirm-banner">
            Please confirm your email address to invite people, approve actions, change AI rules and open billing.{" "}
            <button type="button" className="btn-s" onClick={() => go("account")}>Confirm now</button>
          </div>)}
        {children}
      </main>
    </div>
  );
}
