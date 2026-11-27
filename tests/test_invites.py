"""B6b: team invitations. Proves: only admins/owners invite and never above their own role; the link works once, expires and is hash-only;
only the invited, CONFIRMED address can accept; revoked/replaced/orphaned invites die; existing roles never change; one workspace never
touches another's invites; the trail holds no address; export and erasure cover the table."""
import re
from datetime import timedelta

from sqlalchemy import select

from app.models.base import utcnow
from app.models.identity import Membership, User
from app.models.invite import WorkspaceInvite
from app.models.enums import Role
from app.models.identity import Workspace
from app.kernel.audit import SystemEvent
from tests.test_auth_api import PW, login, reg
from tests.test_password_reset import mail  # noqa: F401

BOB = "bob@example.com"


def tok(sender, i=-1):
    m = re.search(r"/accept-invite#token=([\w-]+)", sender.sent[i].text)
    assert m, "no invitation link"
    return m.group(1)


def H(c, email):
    return {"Authorization": f"Bearer {login(c, email).json()['access_token']}"}


def setup(mail):
    c, sender, _ = mail
    reg(c, "alice@example.com")
    from app.database import get_db
    db = mail[2].dependency_overrides[get_db]()
    db.scalar(select(User).where(User.email == "alice@example.com")).email_verified_at = utcnow()      # C12: owners who invite have confirmed their address
    db.commit()
    ha = H(c, "alice@example.com")
    ws = c.post("/workspaces", json={"name": "Acme Co"}, headers=ha).json()
    sender.sent.clear()
    return c, sender, ha, ws["id"]


def verified_user(c, db, email=BOB):
    reg(c, email)
    u = db.scalar(select(User).where(User.email == email))
    u.email_verified_at = utcnow()
    db.commit()
    return H(c, email)


def invite(c, ha, ws, email=BOB, role="member"):
    return c.post(f"/workspaces/{ws}/invites", json={"email": email, "role": role}, headers=ha)


def test_invite_sends_one_email_and_lists_without_token(mail):
    c, sender, ha, ws = setup(mail)
    r = invite(c, ha, ws)
    assert r.status_code == 201 and "token" not in r.text and r.json()["email"] == BOB
    assert len(sender.sent) == 1 and sender.sent[0].to == BOB and "Acme Co" in sender.sent[0].text
    lst = c.get(f"/workspaces/{ws}/invites", headers=ha).json()
    assert len(lst) == 1 and "token" not in str(lst)


def test_unavailable_without_email(client):
    reg(client, "alice@example.com")
    ha = H(client, "alice@example.com")
    ws = client.post("/workspaces", json={"name": "Acme"}, headers=ha).json()["id"]
    assert invite(client, ha, ws).status_code == 503


def test_only_admins_invite_and_never_above_own_role(mail, db_session):
    c, sender, ha, ws = setup(mail)
    hb = verified_user(c, db_session)
    invite(c, ha, ws, BOB, "member")
    assert c.post("/invites/accept", json={"token": tok(sender)}, headers=hb).status_code == 200
    assert invite(c, hb, ws, "carol@example.com").status_code == 403          # a plain member cannot invite
    c.patch(f"/workspaces/{ws}/members/{db_session.scalar(select(User).where(User.email == BOB)).id}",
            json={"role": "admin"}, headers=ha)
    assert invite(c, hb, ws, "carol@example.com", "owner").status_code == 403  # an admin cannot grant owner
    assert invite(c, hb, ws, "carol@example.com", "viewer").status_code == 201


def test_accept_adds_membership_once_and_is_audited_without_address(mail, db_session):
    c, sender, ha, ws = setup(mail)
    hb = verified_user(c, db_session)
    invite(c, ha, ws, BOB, "viewer")
    t = tok(sender)
    r = c.post("/invites/accept", json={"token": t}, headers=hb)
    assert r.status_code == 200 and r.json() == {"workspace_id": ws, "role": "viewer"}
    m = db_session.scalar(select(Membership).join(User, User.id == Membership.user_id).where(User.email == BOB, Membership.workspace_id == ws))
    assert m.role == Role.VIEWER and m.is_active
    assert c.post("/invites/accept", json={"token": t}, headers=hb).status_code == 400
    evs = [e for e in db_session.scalars(select(SystemEvent).where(SystemEvent.workspace_id == ws)) if e.event_type.startswith("invite.")]
    assert {e.event_type for e in evs} == {"invite.created", "invite.accepted"} and BOB not in str([e.payload for e in evs])


def test_only_a_hash_is_stored(mail, db_session):
    c, sender, ha, ws = setup(mail)
    invite(c, ha, ws)
    t = tok(sender)
    row = db_session.scalar(select(WorkspaceInvite))
    assert t not in row.token_hash and len(row.token_hash) == 64


def test_wrong_account_and_unconfirmed_address_cannot_accept(mail, db_session):
    c, sender, ha, ws = setup(mail)
    invite(c, ha, ws)
    t = tok(sender)
    hc = verified_user(c, db_session, "carol@example.com")
    assert c.post("/invites/accept", json={"token": t}, headers=hc).status_code == 400      # someone else's link
    reg(c, BOB)                                                                              # right address, never confirmed
    r = c.post("/invites/accept", json={"token": t}, headers=H(c, BOB))
    assert r.status_code == 403 and db_session.scalar(select(Membership).join(User, User.id == Membership.user_id).where(User.email == BOB)) is None
    assert c.post("/invites/accept", json={"token": t}).status_code == 401                  # signed out


def test_expired_revoked_and_replaced_invites_are_refused(mail, db_session):
    c, sender, ha, ws = setup(mail)
    hb = verified_user(c, db_session)
    first = invite(c, ha, ws).json()
    t1 = tok(sender)
    db_session.scalar(select(WorkspaceInvite)).created_at = utcnow() - timedelta(minutes=5)
    db_session.commit()
    invite(c, ha, ws)                                                                        # replaces the first
    t2 = tok(sender)
    assert c.post("/invites/accept", json={"token": t1}, headers=hb).status_code == 400
    second = c.get(f"/workspaces/{ws}/invites", headers=ha).json()
    assert len(second) == 1 and second[0]["id"] != first["id"]
    assert c.delete(f"/workspaces/{ws}/invites/{second[0]['id']}", headers=ha).status_code == 204
    assert c.post("/invites/accept", json={"token": t2}, headers=hb).status_code == 400
    for r in db_session.scalars(select(WorkspaceInvite)):
        r.created_at = utcnow() - timedelta(minutes=5)
    db_session.commit()
    assert invite(c, ha, ws).status_code == 201
    row = db_session.scalars(select(WorkspaceInvite).where(WorkspaceInvite.revoked_at.is_(None))).one()
    row.created_at = utcnow() - timedelta(minutes=5)
    row.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert c.post("/invites/accept", json={"token": tok(sender)}, headers=hb).status_code == 400


def test_cooldown_and_already_member(mail, db_session):
    c, sender, ha, ws = setup(mail)
    assert invite(c, ha, ws).status_code == 201
    assert invite(c, ha, ws).status_code == 429 and len(sender.sent) == 1
    assert invite(c, ha, ws, "alice@example.com").status_code == 409


def test_invite_dies_when_the_inviter_loses_authority(mail, db_session):
    c, sender, ha, ws = setup(mail)
    hb = verified_user(c, db_session)
    invite(c, ha, ws)
    alice = db_session.scalar(select(Membership).where(Membership.workspace_id == ws))
    alice.role = Role.MEMBER
    db_session.commit()
    assert c.post("/invites/accept", json={"token": tok(sender)}, headers=hb).status_code == 400


def test_existing_role_is_never_changed_by_an_invite(mail, db_session):
    c, sender, ha, ws = setup(mail)
    hb = verified_user(c, db_session)
    invite(c, ha, ws, BOB, "admin")
    t = tok(sender)
    c.post("/invites/accept", json={"token": t}, headers=hb)
    bob_id = db_session.scalar(select(User).where(User.email == BOB)).id
    c.patch(f"/workspaces/{ws}/members/{bob_id}", json={"role": "viewer"}, headers=ha)
    row = db_session.scalar(select(WorkspaceInvite))
    row.accepted_at = None                                                                    # simulate a second, fresh invitation
    row.created_at = utcnow() - timedelta(minutes=5)
    db_session.commit()
    assert c.post("/invites/accept", json={"token": t}, headers=hb).json()["role"] == "viewer"


def test_other_workspaces_cannot_see_or_revoke_invites(mail, db_session):
    c, sender, ha, ws = setup(mail)
    inv = invite(c, ha, ws).json()
    hc = verified_user(c, db_session, "carol@example.com")
    ws2 = c.post("/workspaces", json={"name": "Other"}, headers=hc).json()["id"]
    assert c.get(f"/workspaces/{ws}/invites", headers=hc).status_code in (403, 404)
    assert c.delete(f"/workspaces/{ws2}/invites/{inv['id']}", headers=hc).status_code == 404   # right workspace, wrong invite
    assert c.get(f"/workspaces/{ws2}/invites", headers=hc).json() == []


def test_preview_shows_only_to_the_invited_account(mail, db_session):
    c, sender, ha, ws = setup(mail)
    hb = verified_user(c, db_session)
    invite(c, ha, ws, BOB, "member")
    t = tok(sender)
    assert c.post("/invites/preview", json={"token": t}, headers=hb).json() == {"workspace_name": "Acme Co", "role": "member"}
    assert c.post("/invites/preview", json={"token": t}, headers=ha).status_code == 400


def test_invites_are_deleted_with_the_workspace(mail, db_session):
    from app.privacy.erasure import delete_workspace_data
    c, sender, ha, ws = setup(mail)
    invite(c, ha, ws)
    delete_workspace_data(db_session, ws)
    db_session.commit()
    assert db_session.scalar(select(WorkspaceInvite)) is None


def test_an_admin_inviter_cannot_have_an_owner_invite_accepted(mail, db_session):
    c, sender, ha, ws = setup(mail)
    hb = verified_user(c, db_session)
    invite(c, ha, ws, BOB, "admin")
    alice = db_session.scalar(select(Membership).where(Membership.workspace_id == ws))
    alice.role = Role.ADMIN                                  # the inviter is now only an admin...
    db_session.scalar(select(WorkspaceInvite)).role = Role.OWNER   # ...while the stored invite says owner (tampered or stale)
    db_session.commit()
    assert c.post("/invites/accept", json={"token": tok(sender)}, headers=hb).status_code == 400
