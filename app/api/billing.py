"""B4: billing with Polar, one subscription per workspace.

GET  /workspaces/{id}/billing            plan and state (admin, owner: `workspace:update`).
POST /workspaces/{id}/billing/checkout   a Polar checkout link (owner only: `billing:manage`, which only the owner holds).
POST /workspaces/{id}/billing/portal     a Polar customer-portal link to change card, plan or cancel (owner only).
POST /billing/polar/webhook              Polar's events. Public by necessity; trusted ONLY after the signature verifies.
The browser never tells us a payment happened: the plan changes only when a verified webhook says so."""
import json
import logging
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.billing import polar
from app.billing.events import apply_event
from app.billing.notify import queue_billing_emails
from app.billing.plan import is_paid, platform_cap_units, plan_for, subscription
from app.config import Settings, get_settings
from app.database import get_db
from app.identity.context import WorkspaceContext, require_permission

logger = logging.getLogger(__name__)
router = APIRouter(tags=["billing"])


class BillingView(BaseModel):
    enabled: bool
    plan: Literal["free", "paid"]
    status: Optional[str]
    current_period_end: Optional[datetime]
    cancel_at_period_end: bool
    payment_problem: bool
    monthly_ai_cap_units: Optional[int]


class LinkView(BaseModel):
    url: str


def _http(exc: polar.BillingError) -> HTTPException:
    return HTTPException(exc.http, {"code": exc.code, "message": exc.message})


def _view(db: Session, settings: Settings, ws_id: str) -> BillingView:
    row = subscription(db, ws_id)
    return BillingView(enabled=settings.billing_enabled, plan=plan_for(db, settings, ws_id), status=row.status if row else None,
                       current_period_end=row.current_period_end if row else None, cancel_at_period_end=bool(row and row.cancel_at_period_end),
                       payment_problem=bool(row and row.status == "past_due"), monthly_ai_cap_units=platform_cap_units(db, settings, ws_id))


@router.get("/workspaces/{workspace_id}/billing", response_model=BillingView)
def get_billing(ctx: WorkspaceContext = Depends(require_permission("workspace:update")), db: Session = Depends(get_db),
                settings: Settings = Depends(get_settings)) -> BillingView:
    return _view(db, settings, ctx.workspace.id)


@router.post("/workspaces/{workspace_id}/billing/checkout", response_model=LinkView)
def checkout(ctx: WorkspaceContext = Depends(require_permission("billing:manage")), db: Session = Depends(get_db),
             settings: Settings = Depends(get_settings)) -> LinkView:
    try:
        polar.require_configured(settings)
        if is_paid(db, ctx.workspace.id):
            raise HTTPException(409, {"code": "already_subscribed", "message": "This workspace already has a paid plan. Use Manage billing to change it"})
        back = f"{settings.frontend_url.rstrip('/')}/billing"
        return LinkView(url=polar.create_checkout(settings, workspace_id=ctx.workspace.id, email=ctx.user.email, success_url=f"{back}?checkout=done"))
    except polar.BillingError as exc:
        raise _http(exc)


@router.post("/workspaces/{workspace_id}/billing/portal", response_model=LinkView)
def portal(ctx: WorkspaceContext = Depends(require_permission("billing:manage")), db: Session = Depends(get_db),
           settings: Settings = Depends(get_settings)) -> LinkView:
    try:
        polar.require_configured(settings)
        if subscription(db, ctx.workspace.id) is None:
            raise HTTPException(409, {"code": "no_subscription", "message": "There is nothing to manage yet. Choose a plan first"})
        return LinkView(url=polar.create_portal(settings, workspace_id=ctx.workspace.id, return_url=f"{settings.frontend_url.rstrip('/')}/billing"))
    except polar.BillingError as exc:
        raise _http(exc)


@router.post("/billing/polar/webhook")
async def polar_webhook(request: Request, background: BackgroundTasks, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    raw = await request.body()
    try:
        polar.verify_webhook(settings, raw, {k.lower(): v for k, v in request.headers.items()})
    except polar.BillingError as exc:
        if exc.code == "invalid_signature":
            logger.warning("Billing webhook refused: invalid signature")
        raise HTTPException(503, {"code": "billing_not_configured", "message": "Billing is not set up yet"}) if exc.code == "billing_off" else _http(exc)
    try:
        event = json.loads(raw)
    except ValueError:
        return {"status": "ignored_event"}
    notices: list = []
    outcome = apply_event(db, settings, event, notices)
    if outcome == "applied":
        queue_billing_emails(db, settings, request.app.state.email_sender, background, notices)
    logger.info("Billing webhook: %s", outcome)
    return {"status": outcome}
