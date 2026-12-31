"""The app icon: the owner's own picture."""
import os, sys, tempfile
from pathlib import Path

os.environ["SUDOCLIP_DATA"] = tempfile.mkdtemp(prefix="pc-app-")
os.environ.update(DATABASE_URL="", SUDOCLIP_PUBLIC_URL="http://127.0.0.1:8765")
sys.path.insert(0, ".")
from fastapi.testclient import TestClient

from studio import db as database, server, shortcut

database.init()
fails = []


def check(n, got, want=True):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


H = {"Origin": "http://127.0.0.1:8765"}
away = TestClient(server.app, base_url="http://127.0.0.1:8765", client=("203.0.113.9", 5000))
# ---- the owner's own picture
import io
from PIL import Image


def pic(size=(300, 200), kind="PNG", mode="RGB"):
    b = io.BytesIO(); Image.new(mode, size, "red").save(b, kind); return b.getvalue()


put = lambda data, name="my.png", h=H: away.post("/api/app/icon", files={"file": (name, data)}, headers=h)  # noqa: E731
usual = away.get("/brand/icon")
check("the usual icon at first", (usual.headers["content-type"], away.get("/api/status").json()["icon"]), ("image/svg+xml", 0))
for bad in (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", b"MZ" + b"0" * 500, b"", pic()[:80], pic((9000, 9000))):
    check(f"refused: {bad[:12]!r}", put(bad).status_code, 400)
check("too big a file is refused", put(b"x" * (7 * 1024 * 1024)).status_code, 413)
check("another website can't change it", put(pic(), h={"Origin": "https://evil.example"}).status_code, 403)
check("nothing was changed by any of that", shortcut.icon_version(), 0)
for kind in ("PNG", "JPEG", "WEBP", "ICO"):
    check(f"{kind} is taken", put(pic(kind=kind)).status_code, 200)
got = Image.open(io.BytesIO(away.get("/brand/icon").content))
check("it is square and used at once", (got.size, away.get("/brand/icon").headers["cache-control"], away.get("/api/status").json()["icon"] > 0), ((512, 512), "no-cache", True))
check("the desktop icon gets it too", max(Image.open(shortcut.MY_ICO).info["sizes"]), (256, 256))
check("back to the usual one", (away.delete("/api/app/icon", headers=H).status_code, away.get("/brand/icon").content == usual.content, shortcut.MY_ICO.exists()), (200, True, False))

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
