"""B2: data export and deletion endpoints.

  GET    /auth/me/export                  the caller's own data (JSON download)
  DELETE /auth/me                         erase the caller's account (password required)
  GET    /workspaces/{id}/export          the workspace's data (owner only; `workspace:export`)
  DELETE /workspaces/{id}                 delete the workspace and everything in it (owner only; `workspace:delete`; password + exact name)

Deleting is irreversible and always re-asks for the password, so a stolen session alone cannot do it. The password check is throttled
exactly like login.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.auth import _client_ip, _log, _throttle_request, _too_many
from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.database import get_db
from app.identity.context import WorkspaceContext, require_permission
from app.kernel.audit import record_event
from app.models.identity import User
from app.billing.plan import is_paid
from app.privacy.erasure import delete_workspace_data, erase_account, sole_owner_workspaces
from app.privacy.export import account_export, workspace_export
from app.security.passwords import verify_password

router = APIRouter(tags=["privacy"])


class PasswordConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(max_length=1024)


class WorkspaceDelete(PasswordConfirm):
    confirm_name: str = Field(max_length=200)


def _download(data: dict, filename: str) -> JSONResponse:
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


def _reauthenticate(request: Request, db: Session, user: User, password: str, failed_event: str) -> None:
    throttle, ip = request.app.state.auth_throttle, _client_ip(request)
    _throttle_request(request)
    wait = throttle.check_login(user.email, ip)
    if wait is not None:
        raise _too_many(wait)
    if not verify_password(password, user.password_hash):
        throttle.record_failure(user.email, ip)
        _log(db, user.id, failed_event, request)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password is incorrect")
    throttle.record_success(user.email, ip)


@router.get("/auth/me/export")
def export_my_data(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                   settings: Settings = Depends(get_settings)):
    data = account_export(db, user, settings.privacy_export_max_rows)
    _log(db, user.id, "data_exported", request)
    db.commit()
    return _download(data, "my-data.json")


@router.delete("/auth/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(body: PasswordConfirm, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    _reauthenticate(request, db, user, body.password, "account_delete_failed")
    blocking = sole_owner_workspaces(db, user.id)
    if blocking:
        raise HTTPException(status.HTTP_409_CONFLICT, "You are the only owner of: " + ", ".join(sorted(blocking))
                            + ". Make someone else an owner, or delete the workspace, then try again.")
    erase_account(db, user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/workspaces/{workspace_id}/export")
def export_workspace(ctx: WorkspaceContext = Depends(require_permission("workspace:export")), db: Session = Depends(get_db),
                     settings: Settings = Depends(get_settings)):
    data = workspace_export(db, ctx.workspace, settings.privacy_export_max_rows)
    record_event(db, workspace_id=ctx.workspace.id, event_type="workspace.exported", actor=ctx.user.id,
                 payload={"truncated_tables": len(data["meta"]["truncated"])})
    db.commit()
    return _download(data, f"workspace-{ctx.workspace.slug}.json")


@router.delete("/workspaces/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(body: WorkspaceDelete, request: Request, ctx: WorkspaceContext = Depends(require_permission("workspace:delete")),
                     db: Session = Depends(get_db)) -> Response:
    if body.confirm_name.strip() != ctx.workspace.name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Type the workspace name exactly to confirm")
    _reauthenticate(request, db, ctx.user, body.password, "workspace_delete_failed")
    if is_paid(db, ctx.workspace.id):                         # B4: never erase a workspace that is still being billed
        raise HTTPException(status.HTTP_409_CONFLICT, "This workspace has a paid plan. Cancel it under Billing first, then delete the workspace")
    delete_workspace_data(db, ctx.workspace.id)
    _log(db, ctx.user.id, "workspace_deleted", request)      # the only trace: a sign-in-style record for the owner, no workspace content
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
