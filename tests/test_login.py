"""Signing in: nothing is reachable without it, the first login, forgot password, changing it, and signing out.
A server of its own is not needed: the app is asked directly, with a throwaway data folder."""
import contextlib, io, os, re, subprocess, sys, tempfile
os.environ["SUDOCLIP_DATA"] = tempfile.mkdtemp(prefix="pc-login-")
os.environ.update(DATABASE_URL="", SUDOCLIP_PUBLIC_URL="https://clips.example.com", SUDOCLIP_LOGIN="1", SUDOCLIP_HOST="0.0.0.0")
sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from studio import auth, config, db, server
db.init()
fails = []


def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


def said(fn, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = fn(*a)
    return r, out.getvalue()


BASE = "https://clips.example.com"
H = {"Origin": BASE}
new = lambda: TestClient(server.app, base_url=BASE, follow_redirects=False)  # noqa: E731
fresh = lambda: auth._attempts.clear()  # noqa: E731
c = new()

# ---- before there is a login, nothing works but making one
check("the app sends a visitor to the sign-in page", (c.get("/app").status_code, c.get("/app").headers["location"]), (303, "/login"))
check("so does the front page", c.get("/").headers["location"], "/login")
SHUT = ["/api/status", "/api/sync", "/api/jobs", "/api/storage", "/api/accounts", "/media/20260101-000000-abcdef1234/clip01.mp4",
        "/api/clips.zip?ids=a.b", "/api/nothing", "/loginx", "/API/status"]
check("everything else is shut", [c.get(p).status_code for p in SHUT], [401] * len(SHUT))
check("changes are shut too", [c.post("/api/posts", json={}, headers=H).status_code, c.post("/api/upload", content=b"x", headers=H).status_code,
                               c.put("/api/login", json={}, headers=H).status_code], [401] * 3)
check("a platform's sign-in return needs a login", c.get("/oauth/youtube/callback?code=x&state=y").headers.get("location"), "/login")
check("every route is shut unless it is on the short list",
      sorted({r.path for r in server.app.routes if server._open_to_all(r.path.replace("{name}", "x"))}),
      sorted(["/login", "/api/login", "/api/login/setup", "/api/login/forgot", "/healthz", "/favicon.ico", "/brand/icon", "/brand/{name}", "/pub/{token}.mp4"]))
check("the sign-in page and its picture open", [c.get(p).status_code for p in ("/login", "/brand/icon", "/healthz")], [200] * 3)
check("it says a login has to be made, with a code on a server", c.get("/api/login").json(), {"in": False, "setup": True, "code": True})

_, text = said(auth.announce)
code = re.search(r"\n +([a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4})\n", text).group(1)
make = lambda **k: c.post("/api/login/setup", json={"email": "Me@Example.com", "password": "first-password", "code": code, **k}, headers=H)  # noqa: E731
check("a wrong setup code is refused", (make(code="nope").status_code, make(code="").status_code), (400, 400))
check("a short password is refused", make(password="short").status_code, 400)
check("a bad email is refused", make(email="me").status_code, 400)
check("another website can't make the login", c.post("/api/login/setup", json={}, headers={"Origin": "https://evil.example"}).status_code, 403)
r = make()
cookie = r.headers.get("set-cookie", "").lower()
check("the login is made, and signs in", (r.status_code, c.get("/api/status").status_code, c.get("/").headers["location"]), (200, 200, "/app"))
check("the cookie is kept from scripts, other sites and plain http", all(x in cookie for x in ("httponly", "secure", "samesite=lax")))
check("a second login can't be made over it", new().post("/api/login/setup", json={"email": "x@y.zz", "password": "another-one", "code": code}, headers=H).status_code, 400)
check("the password is not kept as text", auth._owner().password_hash, lambda h: h.startswith("scrypt$") and "first-password" not in h)

# ---- signing in
fresh()
d = new()
enter = lambda who, email, pw: who.post("/api/login", json={"email": email, "password": pw}, headers=H)  # noqa: E731
a, b = enter(d, "me@example.com", "wrong-password"), enter(d, "you@example.com", "first-password")
check("a wrong password and a wrong email get the same answer", (a.status_code, b.status_code, a.json() == b.json()), (400, 400, True))
check("the right ones sign in", (enter(d, " ME@example.com", "first-password").status_code, d.get("/api/status").json()["login"]), (200, "me@example.com"))
check("a made-up cookie doesn't", TestClient(server.app, base_url=BASE, cookies={auth.COOKIE: "x" * 43}).get("/api/status").status_code, 401)
e = new()
check("guessing is stopped", [enter(e, "me@example.com", f"guess-{i}").status_code for i in range(12)][-1], 429)
other = {**H, "X-Forwarded-For": "1.2.3.4, 203.0.113.7"}
local = TestClient(server.app, base_url=BASE, client=("127.0.0.1", 5000))
check("behind a web server, each visitor has their own limit", (server._who_asks(type("R", (), {"client": type("C", (), {"host": "127.0.0.1"}), "headers": {"x-forwarded-for": other["X-Forwarded-For"]}})),), ("203.0.113.7",))

# ---- forgot password
fresh()
r, text = said(lambda: e.post("/api/login/forgot", headers=H))
temp = re.search(r"Password:\s+(\S+)", text).group(1)
check("the new password is printed in the terminal, and never sent to the browser", (r.status_code, "me@example.com" in text, temp in r.text, len(temp)), (200, True, False, 19))
check("the old password still works until the new one is used", enter(new(), "me@example.com", "first-password").status_code, 200)
_, again = said(lambda: e.post("/api/login/forgot", headers=H))
check("pressing it again prints the same one", temp in again)
check("the new one needs the right email too", enter(e, "you@example.com", temp).status_code, 400)
check("it signs in", (enter(e, "me@example.com", temp).status_code, e.get("/api/status").status_code), (200, 200))
check("from then on it is the password", (enter(new(), "me@example.com", "first-password").status_code, enter(new(), "me@example.com", temp).status_code), (400, 200))
check("browsers signed in before are signed out", (c.get("/api/status").status_code, d.get("/api/status").status_code), (401, 401))
fresh()
_, text = said(lambda: new().post("/api/login/forgot", headers=H))
late = re.search(r"Password:\s+(\S+)", text).group(1)
auth._reset["until"] = 1
check("after half an hour it no longer works", enter(new(), "me@example.com", late).status_code, 400)
said(lambda: [new().post("/api/login/forgot", headers=H) for _ in range(5)])
check("the button can't flood the terminal", new().post("/api/login/forgot", headers=H).status_code, 429)

# ---- changing it, and signing out
fresh()
change = lambda **k: e.put("/api/login", json={"old": temp, "email": "", "password": "", **k}, headers=H).status_code  # noqa: E731
check("changing it needs the current password", change(old="nope", password="second-password"), 400)
check("a new password", (change(password="second-password"), e.get("/api/status").status_code, enter(new(), "me@example.com", "second-password").status_code), (200, 200, 200))
check("a new email", (change(old="second-password", email="new@example.com"), enter(new(), "new@example.com", "second-password").status_code), (200, 200))
kept = e.cookies.get(auth.COOKIE)
check("signing out", (e.delete("/api/login", headers=H).status_code, e.get("/api/status").status_code), (200, 401))
check("the old cookie is dead", TestClient(server.app, base_url=BASE, cookies={auth.COOKIE: kept}).get("/api/status").status_code, 401)

# ---- from the terminal, while the server runs
out = subprocess.run([sys.executable, "-m", "studio.auth"], capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"}).stdout
pw = re.search(r"Password:\s+(\S+)", out).group(1)
fresh()
check("python -m studio.auth prints a password that works", (enter(new(), "new@example.com", pw).status_code, enter(new(), "new@example.com", "second-password").status_code), (200, 400))

run = lambda *a, **e: subprocess.run([sys.executable, "-m", "studio.auth", *a], capture_output=True, text=True, encoding="utf-8", errors="replace",  # noqa: E731
                                     env={**os.environ, "PYTHONIOENCODING": "utf-8", **e})
empty = tempfile.mkdtemp(prefix="pc-login2-")
check("with an email it makes the first login too", ("There is no login yet" in run(SUDOCLIP_DATA=empty).stdout, "Password:" in run("First@Example.com", SUDOCLIP_DATA=empty).stdout,
                                                    "first@example.com" in run(SUDOCLIP_DATA=empty).stdout), (True, True, True))
check("a bad email changes nothing", run("nope", SUDOCLIP_DATA=empty).returncode, 1)

# ---- someone's own computer
config.HOST, config.PUBLIC_URL, was = "127.0.0.1", "http://127.0.0.1:8765", sys.platform
sys.platform = "win32"
check("no setup code on your own PC", auth.needs_code(), False)
sys.platform = "linux"
check("a Linux server always asks for it", auth.needs_code())
sys.platform = was

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
