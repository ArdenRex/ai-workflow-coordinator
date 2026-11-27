"""Operator tools for sign-in problems that a person cannot fix themselves. Run on the server (it needs DATABASE_URL), never over HTTP.

    python -m app.auth_admin reset-mfa person@example.com

C16: turns two-factor sign-in OFF for one account (the person lost both their authenticator and their backup codes), deletes its secret and backup
codes, and signs the account out everywhere. Verify the person's identity first: this removes a protection. The account's password is untouched, so
they sign in with it and can set two-factor up again. Writes an `mfa_reset_by_operator` entry in the account's activity. Prints fixed text only."""
import sys
from typing import List, Optional

from sqlalchemy import select, update

from app.database import get_session_factory
from app.models.identity import AuthEvent, User
from app.models.mfa import MfaBackupCode, UserMfa


def reset_mfa(session_factory, email: str) -> str:
    """Returns "reset", "not_enabled" or "no_such_account"."""
    db = session_factory()
    try:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            return "no_such_account"
        row = db.scalar(select(UserMfa).where(UserMfa.user_id == user.id))
        if row is None:
            return "not_enabled"
        db.execute(MfaBackupCode.__table__.delete().where(MfaBackupCode.user_id == user.id))
        db.execute(UserMfa.__table__.delete().where(UserMfa.user_id == user.id))
        db.execute(update(User).where(User.id == user.id).values(token_version=User.token_version + 1))
        db.add(AuthEvent(user_id=user.id, event_type="mfa_reset_by_operator", ip="operator"))
        db.commit()
        return "reset"
    finally:
        db.close()


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2 or argv[0] != "reset-mfa":
        print("usage: python -m app.auth_admin reset-mfa person@example.com")
        return 2
    result = reset_mfa(get_session_factory(), argv[1])
    print({"reset": "Two-factor sign-in turned off and the account signed out everywhere.",
           "not_enabled": "That account does not have two-factor sign-in on. Nothing changed.",
           "no_such_account": "No account with that address. Nothing changed."}[result])
    return 0 if result == "reset" else 1


if __name__ == "__main__":
    sys.exit(main())
