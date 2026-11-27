"""B2: data export. Two documents, both built from EXPLICIT per-table column allow-lists, so a new column or table is never exported
by accident, and nothing secret can leak (credential config and ciphertext, password hashes, one-time OAuth state, other people's
private preferences are not on any list). JSON values pass through the audit redactor too. Each table is capped
(`privacy_export_max_rows`, newest first); a table that hit the cap is named under `meta.truncated`.

    account_export(db, user, limit)             what the Service holds about ONE person, across workspaces
    workspace_export(db, workspace, limit)      what a workspace holds (owner only), without credentials' secrets or private preferences
"""
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from sqlalchemy import Table, and_, or_, select
from sqlalchemy.orm import Session

from app.database import Base
from app.kernel.audit import redact
from app.models.base import utcnow
from app.models.identity import AuthEvent, Membership, User, Workspace

import app.models  # noqa: F401  (registers every table)

T = Base.metadata.tables

# table -> columns that may leave the system. Order is the order they appear in each exported row.
EXPORT_COLUMNS: Dict[str, List[str]] = {
    "credentials": ["id", "provider", "name", "version", "is_active", "created_by", "created_at", "rotated_at", "revoked_at", "last_tested_at", "last_test_ok"],
    "memory_items": ["id", "kind", "status", "title", "content", "tags", "source_kind", "source_label", "observed_at", "expires_at", "created_by", "created_by_agent", "created_at", "ended_at"],
    "workspace_policies": ["version", "autonomy_level", "disabled_tools", "approval_required_tools", "risk_overrides", "execution_limit", "auto_execute_tools", "approval_routing", "escalation", "updated_by", "updated_at"],
    "workflow_definitions": ["id", "workflow_key", "version", "status", "name", "definition", "created_by", "created_at", "archived_at"],
    "workflow_schedules": ["id", "workflow_key", "interval_seconds", "enabled", "armed_by", "next_fire_at", "last_fired_at", "fired_count", "skipped_count", "disabled_reason", "created_at"],
    "orchestration_plans": ["id", "status", "template_key", "goal_chars", "step_count", "requested_by", "error_code", "created_at", "started_at", "finished_at"],
    "agent_runs": ["id", "agent_id", "status", "goal_chars", "requested_by", "error_code", "steps_used", "tool_calls_used", "llm_calls_used", "created_at", "started_at", "finished_at"],
    "workflow_runs": ["id", "workflow_key", "version", "status", "trigger_type", "requested_by", "step_count", "error_code", "created_at", "started_at", "finished_at"],
    "workflow_events": ["id", "event_type", "event_ref", "emitted_by", "matched_count", "started_count", "skipped_count", "dispatched_at"],
    "tool_executions": ["id", "tool_id", "agent", "risk_level", "status", "requested_by", "input", "output", "error", "created_at", "started_at", "finished_at"],
    "approvals": ["id", "execution_id", "status", "requested_by", "decided_by", "decided_at", "expires_at", "reason", "created_at"],
    "system_events": ["id", "event_type", "actor", "execution_id", "payload", "created_at"],
    "ai_usage_daily": ["id", "day", "source", "calls", "failed_calls", "input_units", "output_units", "created_at"],
    "workspace_subscriptions": ["id", "status", "current_period_end", "cancel_at_period_end", "created_at"],
    "workspace_invites": ["id", "role", "invited_by", "created_at", "expires_at", "accepted_at", "revoked_at"],      # no address, no token hash
    "workspace_ai_limits": ["id", "monthly_cap_units", "updated_by", "created_at"],
}
# Handled by hand below, or deliberately left out. Every table must be in exactly one of the three places (a test enforces it).
HANDLED_BY_HAND = {"users", "workspaces", "memberships", "auth_events"}
EXCLUDED = {
    "oauth_states": "one-time sign-in handshake values (security data, expires in minutes)",
    "plan_steps": "internal step bookkeeping (digests only); the plan row carries the outcome",
    "workflow_run_steps": "internal step bookkeeping (digests only); the run row carries the outcome",
    "password_reset_tokens": "one-time security tokens (hashed, expire in minutes)",
    "email_verification_tokens": "one-time email-confirmation tokens (hashed, expire in a day)",
    "user_mfa": "two-factor secret (stored encrypted); the export says only whether two-factor is on",
    "mfa_backup_codes": "two-factor backup codes (stored only as keyed hashes)",
    "usage_alerts": "internal bookkeeping: which allowance emails were already sent (no address, no content)",
    "operator_alerts": "platform-wide operator alert state, holds no tenant or personal data",
    "scheduler_heartbeats": "platform-wide, holds no tenant or personal data",
}
ORDER_BY = {"workspace_policies": "updated_at", "workflow_events": "dispatched_at", "system_events": "created_at"}


def _val(v: Any) -> Any:
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Enum):
        return v.value
    return v


def _rows(db: Session, name: str, where, limit: int, truncated: List[str]) -> List[dict]:
    t: Table = T[name]
    cols = [t.c[c] for c in EXPORT_COLUMNS[name]]
    order = t.c[ORDER_BY.get(name, "created_at")]
    got = db.execute(select(*cols).where(where).order_by(order.desc()).limit(limit + 1)).all()
    if len(got) > limit:
        truncated.append(name)
        got = got[:limit]
    return [redact({c.name: _val(v) for c, v in zip(cols, r)}) for r in got]


def _meta(limit: int, truncated: List[str], kind: str) -> dict:
    return {"kind": kind, "generated_at": utcnow().isoformat(), "row_limit_per_table": limit, "truncated": sorted(truncated),
            "note": "Credentials are listed without their secrets. Sign-in records are in the account export."}


def account_export(db: Session, user: User, limit: int) -> dict:
    """Everything tied to this one person. Rows are matched by the person's id; nothing about other people is selected."""
    trunc: List[str] = []
    ws_rows = db.execute(select(Workspace.id, Workspace.name, Membership.role, Membership.is_active, Membership.created_at)
                         .join(Membership, Membership.workspace_id == Workspace.id).where(Membership.user_id == user.id)).all()
    events = db.execute(select(AuthEvent.event_type, AuthEvent.ip, AuthEvent.created_at).where(AuthEvent.user_id == user.id)
                        .order_by(AuthEvent.created_at.desc()).limit(limit + 1)).all()
    if len(events) > limit:
        trunc.append("auth_events"); events = events[:limit]
    me = lambda *cols: or_(*[T[c[0]].c[c[1]] == user.id for c in cols])        # noqa: E731
    mine = {
        "private_and_authored_memory": _rows(db, "memory_items", or_(T["memory_items"].c.owner_user_id == user.id, T["memory_items"].c.created_by == user.id), limit, trunc),
        "requests_run_for_you": _rows(db, "tool_executions", T["tool_executions"].c.requested_by == user.id, limit, trunc),
        "approvals_you_requested_or_decided": _rows(db, "approvals", me(("approvals", "requested_by"), ("approvals", "decided_by")), limit, trunc),
        "plans": _rows(db, "orchestration_plans", T["orchestration_plans"].c.requested_by == user.id, limit, trunc),
        "agent_runs": _rows(db, "agent_runs", T["agent_runs"].c.requested_by == user.id, limit, trunc),
        "workflow_runs": _rows(db, "workflow_runs", T["workflow_runs"].c.requested_by == user.id, limit, trunc),
        "workflow_definitions_you_created": _rows(db, "workflow_definitions", T["workflow_definitions"].c.created_by == user.id, limit, trunc),
        "recurring_tasks_you_armed": _rows(db, "workflow_schedules", T["workflow_schedules"].c.armed_by == user.id, limit, trunc),
    }
    return {"meta": _meta(limit, trunc, "account"),
            "profile": {"id": user.id, "email": user.email, "full_name": user.full_name, "created_at": _val(user.created_at), "last_login_at": _val(user.last_login_at),
                        "email_approvals": user.email_approvals, "email_usage": user.email_usage,
                        "two_factor_enabled": db.scalar(select(T["user_mfa"].c.enabled_at).where(T["user_mfa"].c.user_id == user.id)) is not None},
            "workspaces": [{"id": i, "name": n, "role": _val(r), "active": a, "joined_at": _val(c)} for i, n, r, a, c in ws_rows],
            "sign_in_activity": [{"event": e, "ip": ip, "at": _val(at)} for e, ip, at in events],
            **mine}


def workspace_export(db: Session, ws: Workspace, limit: int) -> dict:
    """The workspace's own data. Private preferences (memory with an owner) belong to that person and are not included."""
    trunc: List[str] = []
    members = db.execute(select(User.id, User.email, User.full_name, Membership.role, Membership.is_active, Membership.created_at)
                         .join(Membership, Membership.user_id == User.id).where(Membership.workspace_id == ws.id)).all()
    out: Dict[str, Any] = {"meta": _meta(limit, trunc, "workspace"),
                           "workspace": {"id": ws.id, "name": ws.name, "slug": ws.slug, "created_at": _val(ws.created_at)},
                           "members": [{"user_id": i, "email": e, "full_name": n, "role": _val(r), "active": a, "joined_at": _val(c)} for i, e, n, r, a, c in members]}
    for name in EXPORT_COLUMNS:
        t = T[name]
        where = t.c.workspace_id == ws.id
        if name == "memory_items":
            where = and_(where, t.c.owner_user_id.is_(None))
        out[name] = _rows(db, name, where, limit, trunc)
    out["meta"]["truncated"] = sorted(trunc)
    return out
