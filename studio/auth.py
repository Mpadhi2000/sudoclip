"""The one owner everything belongs to, their email and password, and limits on how often things may be asked for.

`python -m studio.auth` in SudoClip's folder makes a new password and prints it, for when the old one is forgotten.
`python -m studio.auth you@example.com` does the same and sets the email too: it can also make the first login."""
import collections
import hashlib
import hmac
import re
import secrets
import sys
import threading
import time
from urllib.parse import urlparse

import sqlalchemy as sa

from . import config, db

_attempts = collections.defaultdict(collections.deque)
_lock = threading.Lock()


class AuthError(ValueError):
    pass


def throttle(key: str, limit: int, window: int):
    """Raise if `key` has been used more than `limit` times in the last `window` seconds."""
    now, key = time.time(), key[:200]
    with _lock:
        if len(_attempts) > 20000:     # never let the store of attempts grow without limit
            for k in [k for k, v in _attempts.items() if not v or v[-1] < now - 3600]:
                del _attempts[k]
        q = _attempts[key]
        while q and q[0] < now - window:
            q.popleft()
        if len(q) >= limit:
            raise AuthError("Too many attempts. Wait a few minutes and try again.")
        q.append(now)


LOCAL_ID = "u_local"
_local = None


def local_user():
    """Everything belongs to one owner. If this folder was used by a SudoClip with accounts before, the oldest one
    becomes the owner, so nothing they made is lost."""
    global _local
    if _local is None:
        with db.engine.begin() as c:
            u = c.execute(sa.select(db.users).order_by(db.users.c.created_at).limit(1)).first()
            if not u:
                c.execute(db.users.insert().values(id=LOCAL_ID, email="you@localhost", name="You", is_admin=True, created_at=time.time()))
                u = c.execute(sa.select(db.users)).first()
        config.user_dir(u.id).mkdir(parents=True, exist_ok=True)
        _local = u
    return _local


def user_ids() -> list:
    return [local_user().id]


# ---------------------------------------------------------------- the owner's email and password
COOKIE = "peakcut_login"
STAY_DAYS = 30
RESET_MINUTES = 30
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,180}\.[A-Za-z]{2,24}$")
_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"      # nothing that looks like something else when read off a terminal
_hashing = threading.Lock()                       # one password checked at a time: each takes 32 MB of memory
_setup = threading.Lock()
_seen: dict = {}                                  # sign-ins checked in the last minute: token hash -> (checked, expires)
_code = ""                                        # what has to be typed to make the first login on a server
_reset = {"password": "", "until": 0.0}           # the random password made by "Forgot password?", until it is used


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    with _hashing:
        h = hashlib.scrypt(password.encode(), salt=salt, dklen=32, maxmem=64 * 1024 * 1024, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, h = stored.split("$")
        with _hashing:
            got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), dklen=32, maxmem=64 * 1024 * 1024,
                                 n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(got.hex(), h)
    except (ValueError, AttributeError):
        return False


def _random(groups: int = 4) -> str:
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(groups))


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _owner():
    """The owner as saved right now (the password may have been changed from the terminal)."""
    with db.engine.connect() as c:
        return c.execute(sa.select(db.users).where(db.users.c.id == local_user().id)).first()


def needs_setup() -> bool:
    return not _owner().password_hash


def needs_code() -> bool:
    """On a server the first visitor could be anyone, so making the login asks for a code printed in the terminal.
    On someone's own Windows PC or Mac, reachable only from that computer, it doesn't."""
    own = {"127.0.0.1", "localhost", "::1"}
    return not (sys.platform in ("win32", "darwin") and config.HOST in own and urlparse(config.PUBLIC_URL).hostname in own)


def _print_box(*lines):
    print("\n  " + "-" * 62 + "\n" + "\n".join("  " + x for x in lines) + "\n  " + "-" * 62 + "\n", flush=True)


def announce():
    """Said in the terminal when SudoClip starts and no login has been made yet."""
    global _code
    if not config.LOGIN or not needs_setup():
        return
    if needs_code():
        _code = _code or _random(3)
        _print_box("Make your SudoClip login: open SudoClip and type this setup code:", "", "    " + _code)
    else:
        _print_box("Make your SudoClip login: open SudoClip and choose an email and password.")


def _rules(email: str, password: str):
    if not EMAIL_RE.match(email):
        raise AuthError("Type a whole email address, like name@example.com.")
    if len(password) < 8:
        raise AuthError("Use a password of at least 8 characters.")
    if len(password) > 200:
        raise AuthError("That password is too long.")


def _save(email: str, password: str):
    """The login from now on. Every browser that was signed in is signed out."""
    global _local
    hashed = hash_password(password)
    with db.engine.begin() as c:
        c.execute(db.users.update().where(db.users.c.id == local_user().id).values(email=email, password_hash=hashed))
        c.execute(db.logins.delete())
    _seen.clear()
    _reset.update(password="", until=0.0)
    _local = None


def _sign_in() -> str:
    token, now = secrets.token_urlsafe(32), time.time()
    with db.engine.begin() as c:
        c.execute(db.logins.delete().where(db.logins.c.expires_at < now))
        c.execute(db.logins.insert().values(token_hash=_h(token), user_id=local_user().id, created_at=now,
                                            expires_at=now + STAY_DAYS * 86400))
    return token


def setup(email: str, password: str, code: str = "") -> str:
    """The first login. Returns the token for the browser's cookie, like login() and change()."""
    email = email.strip().lower()
    with _setup:
        if not needs_setup():
            raise AuthError("There is already a login. Sign in with it.")
        if needs_code() and not (_code and hmac.compare_digest(code.strip().lower().encode(), _code.encode())):
            raise AuthError("That setup code isn't right. It is printed in the terminal each time SudoClip starts.")
        _rules(email, password)
        _save(email, password)
    return _sign_in()


def login(email: str, password: str) -> str:
    u, email = _owner(), email.strip().lower()
    right = hmac.compare_digest(email.encode(), u.email.lower().encode())
    typed = password.strip().lower()
    if right and _reset["password"] and time.time() < _reset["until"] and hmac.compare_digest(typed.encode(), _reset["password"].encode()):
        _save(u.email, typed)                     # the random password is the password from here on
        return _sign_in()
    # the password is checked for a wrong email too, so the time it takes doesn't tell which of the two was wrong
    if not verify_password(password, u.password_hash or "") or not right:
        raise AuthError("That email or password isn't right.")
    return _sign_in()


def forgot():
    """Print a random password in the terminal. The old one keeps working until the random one is used, so
    somebody else pressing the button changes nothing."""
    u = _owner()
    if not u.password_hash:
        return
    if not _reset["password"] or time.time() > _reset["until"]:
        _reset.update(password=_random(), until=time.time() + RESET_MINUTES * 60)
    _print_box("Forgot password: sign in to SudoClip with", "", "    Email:     " + u.email, "    Password:  " + _reset["password"], "",
               f"It works for {RESET_MINUTES} minutes. Once used, it is your password: change it in Settings, Login.")


def change(old: str, email: str, password: str) -> str:
    """A new email or password (empty: kept as it is). Other browsers are signed out."""
    u = _owner()
    if not verify_password(old, u.password_hash or ""):
        raise AuthError("Your current password isn't right.")
    email, password = email.strip().lower() or u.email, password or old
    _rules(email, password)
    _save(email, password)
    return _sign_in()


def signed_in(token: str) -> bool:
    if not token:
        return False
    h, now = _h(token), time.time()
    got = _seen.get(h)
    if not got or now - got[0] > 60:              # looked up once a minute, not for every picture on the page
        with db.engine.connect() as c:
            row = c.execute(sa.select(db.logins.c.expires_at).where(db.logins.c.token_hash == h)).first()
        if not row:
            _seen.pop(h, None)
            return False
        got = _seen[h] = (now, row.expires_at)
    return now < got[1]


def sign_out(token: str):
    with db.engine.begin() as c:
        c.execute(db.logins.delete().where(db.logins.c.token_hash == _h(token)))
    _seen.pop(_h(token), None)


if __name__ == "__main__":
    db.init()
    to = sys.argv[1].strip().lower() if len(sys.argv) > 1 else ""
    if to and not EMAIL_RE.match(to):
        sys.exit("\n  Type a whole email address, like name@example.com.\n")
    if needs_setup() and not to:
        print("\n  There is no login yet. Open SudoClip to make one, or add your email to this command.\n")
    else:
        new = _random()
        _save(to or _owner().email, new)
        _print_box("Sign in to SudoClip with", "", "    Email:     " + _owner().email, "    Password:  " + new, "",
                   "Change it in Settings, Login.")
