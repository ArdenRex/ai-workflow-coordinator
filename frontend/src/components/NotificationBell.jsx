import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { hasPermission } from "../permissions";
import { buildNotifications, loadRead, NOTIFY_POLL_MS, saveRead, unreadOf } from "../notifications";

// Polls the person's own approvals and plans while the tab is visible and turns them into notifications.
// A failed lookup keeps the last list and never shows an error: notifications are a convenience, not a gate.
export function useNotifications(wsId, userId, permissions) {
  const canPlans = hasPermission(permissions, "agent:run");   // the plans list needs this right; skip the call otherwise
  const [items, setItems] = useState([]); const [read, setRead] = useState([]);
  const alive = useRef(true);
  useEffect(() => { setRead(loadRead(userId, wsId)); setItems([]); }, [userId, wsId]);
  const refresh = useCallback(async () => {
    if (!wsId) return;
    const [a, p] = await Promise.all([api.approvals(wsId).catch(() => null), canPlans ? api.plans(wsId).catch(() => null) : Promise.resolve([])]);
    if (!alive.current || (a === null && p === null)) return;
    setItems((prev) => { const next = buildNotifications({ approvals: a, plans: p, meId: userId }); return next.length || a !== null ? next : prev; });
  }, [wsId, userId, canPlans]);
  useEffect(() => {
    alive.current = true; refresh();
    const t = setInterval(() => { if (document.visibilityState !== "hidden") refresh(); }, NOTIFY_POLL_MS);
    return () => { alive.current = false; clearInterval(t); };
  }, [refresh]);
  const markRead = (ids) => setRead((r) => { const next = Array.from(new Set([...r, ...ids])); saveRead(userId, wsId, next); return next; });
  return { items, read, unread: unreadOf(items, read), markRead, refresh };
}

export default function NotificationBell({ n, onNavigate }) {
  const [open, setOpen] = useState(false);
  const count = n.unread.length;
  const go = (it) => { n.markRead([it.id]); setOpen(false); onNavigate(it.page); };
  return (
    <div className="notif">
      <button className="nav" aria-expanded={open} aria-controls="notif-panel" onClick={() => setOpen(!open)} aria-label={count ? `Notifications, ${count} unread` : "Notifications"}>
        <span>Notifications</span>{count > 0 && <span className="badge" data-testid="notif-badge">{count > 9 ? "9+" : count}</span>}
      </button>
      {open && (
        <div id="notif-panel" className="notif-panel" role="region" aria-label="Notifications">
          {n.items.length === 0 ? <p className="hint">Nothing new. We will tell you here when an approval is waiting, a request is decided or a plan fails.</p> : (<>
            <ul className="notif-list">{n.items.map((it) => (
              <li key={it.id}><button className={`notif-item ${n.read.includes(it.id) ? "read" : ""}`} onClick={() => go(it)}>
                <span className={`dot ${it.tone}`} aria-hidden="true" />{it.text}</button></li>))}</ul>
            {count > 0 && <button className="btn-s" onClick={() => n.markRead(n.items.map((i) => i.id))}>Mark all as read</button>}
          </>)}
        </div>)}
    </div>
  );
}
