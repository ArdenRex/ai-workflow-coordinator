"""One-click connect endpoints.

GET  /workspaces/{id}/oauth/providers   which providers can be connected with one click here (needs connection:write)
POST /workspaces/{id}/oauth/start       returns the provider's consent URL for the signed-in person
GET  /oauth/callback                    the provider sends the browser back here (no bearer token is possible in a redirect:
                                        the single-use `state` created by /start is what authenticates it). Always redirects to
                                        the web app with a short code; never shows, logs or stores the authorization code."""
from typing import List, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.identity.context import WorkspaceContext, require_permission
from app.oauth import service
from app.oauth.providers import PROVIDERS, is_available

router = APIRouter(prefix="/workspaces/{workspace_id}/oauth", tags=["oauth"])
callback_router = APIRouter(prefix="/oauth", tags=["oauth"])


class ProviderOut(BaseModel):
    provider: str
    label: str
    available: bool


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(max_length=32)
    allow_write: bool = False
    name: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$")


class StartResponse(BaseModel):
    authorize_url: str


@router.get("/providers", response_model=List[ProviderOut])
def providers(ctx: WorkspaceContext = Depends(require_permission("connection:write")),
              settings: Settings = Depends(get_settings)):
    return [ProviderOut(provider=p.id, label=p.label, available=is_available(settings, p)) for p in PROVIDERS.values()]


@router.post("/start", response_model=StartResponse)
def start(body: StartRequest, ctx: WorkspaceContext = Depends(require_permission("connection:write")),
          db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    provider = PROVIDERS.get(body.provider)
    if provider is None:
        raise HTTPException(422, "Unknown system")
    if not is_available(settings, provider):
        raise HTTPException(503, "One-click connect is not set up for this system yet. Use the advanced option or ask your administrator.")
    url = service.start(db, settings, workspace_id=ctx.workspace.id, user_id=ctx.user.id, provider=provider,
                        name=body.name, allow_write=body.allow_write)
    return StartResponse(authorize_url=url)


@callback_router.get("/callback", include_in_schema=False)
def callback(code: Optional[str] = Query(default=None, max_length=2048), state: Optional[str] = Query(default=None, max_length=256),
             error: Optional[str] = Query(default=None, max_length=100),
             db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    if not settings.frontend_url:
        return JSONResponse({"detail": "One-click connect is not configured"}, status_code=503)
    target = f"{settings.frontend_url.rstrip('/')}/connections"
    try:
        if error or not code or not state:
            if state:                                              # the person said no: spend the state so it cannot be reused
                try:
                    service.cancel(db, state)
                except Exception:                                  # noqa: BLE001 - best effort
                    pass
            raise service.ConnectFailed("cancelled" if error else "invalid_state")
        provider, _ = service.finish(db, settings, state=state, code=code)
        query = urlencode({"connected": provider})
    except service.ConnectFailed as exc:
        query = urlencode({"connect_error": exc.code})
    return RedirectResponse(f"{target}?{query}", status_code=303,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
