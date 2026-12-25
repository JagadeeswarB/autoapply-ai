"""Password login for one person. Only a salted hash of the password is stored.

Forgot the password? Run: python -m services.auth reset
"""
import hashlib
import hmac
import secrets
import sys
import time
from datetime import datetime, timedelta

from sqlalchemy import delete

from services import db

COOKIE = "autoapply_session"
MIN_LENGTH = 10
SESSION_DAYS = 14
FREE_ATTEMPTS = 5


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex()


def has_password():
    return bool(db.get_setting("password"))


def set_password(password):
    if len(password) < MIN_LENGTH:
        raise ValueError(f"Use at least {MIN_LENGTH} characters.")
    salt = secrets.token_bytes(16)
    db.set_setting("password", {"salt": salt.hex(), "hash": _hash(password, salt)})
    with db.session() as s:
        s.execute(delete(db.LoginSession))


def check_password(password):
    """Return True or False. Raises PermissionError while too many wrong attempts are being slowed down."""
    stored = db.get_setting("password")
    if not stored:
        return False
    tries = db.get_setting("login_failures") or {"count": 0, "until": 0}
    if time.time() < tries["until"]:
        raise PermissionError(f"Too many attempts. Try again in {int(tries['until'] - time.time()) + 1} seconds.")
    if hmac.compare_digest(_hash(password, bytes.fromhex(stored["salt"])), stored["hash"]):
        db.set_setting("login_failures", {"count": 0, "until": 0})
        return True
    count = tries["count"] + 1
    wait = min(30 * 2 ** (count - FREE_ATTEMPTS), 3600) if count >= FREE_ATTEMPTS else 0
    db.set_setting("login_failures", {"count": count, "until": time.time() + wait})
    return False


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_session():
    token = secrets.token_urlsafe(32)
    now = datetime.now()
    with db.session() as s:
        s.execute(delete(db.LoginSession).where(db.LoginSession.expires < now))
        s.add(db.LoginSession(token_hash=_token_hash(token), expires=now + timedelta(days=SESSION_DAYS)))
    return token


def valid_session(token):
    if not token or not has_password():
        return False
    with db.session() as s:
        row = s.get(db.LoginSession, _token_hash(token))
        return bool(row and row.expires > datetime.now())


def end_session(token):
    with db.session() as s:
        s.execute(delete(db.LoginSession).where(db.LoginSession.token_hash == _token_hash(token or "")))


def reset():
    """Forget the password and sign out everywhere. Jobs and applications are kept."""
    with db.session() as s:
        s.execute(delete(db.LoginSession))
        s.execute(delete(db.Setting).where(db.Setting.name.in_(["password", "login_failures"])))


if __name__ == "__main__":
    if sys.argv[1:] == ["reset"]:
        reset()
        print("Password removed. Open the website on this computer to set a new one.")
    else:
        print("To forget the password, run: python -m services.auth reset")
