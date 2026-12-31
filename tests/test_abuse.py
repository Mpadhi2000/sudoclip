"""Abuse and limit tests against a throwaway SudoClip server. Usage: test_abuse.py <base url> <project root>"""
import sys

import httpx

BASE = sys.argv[1]
ORIGIN = {"Origin": BASE}
fails = []


def check(name, got, want):
    ok = got == want if not callable(want) else want(got)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {got!r}"))
    if not ok:
        fails.append(name)


# The tests only talk to the machine they run on, so they never use the proxy settings from the
# environment: on a machine whose NO_PROXY lists IPv6 addresses, httpx 0.28.1 cannot even build
# its client (InvalidURL on the proxy pattern) and the whole file stops before the first check.
c = httpx.Client(base_url=BASE, timeout=60, trust_env=False)

# ---- big bodies are refused before anything reads them
big = b"x" * (300 * 1024)
check("300 KB settings body refused", c.post("/api/creators", content=big, headers={**ORIGIN, "Content-Type": "application/json"}).status_code, 413)
check("300 KB body to an unknown address refused", c.post("/api/nothing-here", content=big).status_code, 413)


def chunks():
    for _ in range(40):
        yield b"y" * 16384


check("chunked 640 KB body with no length refused", c.post("/api/creators", content=chunks(), headers={**ORIGIN, "Content-Type": "application/json"}).status_code, lambda s: s in (413, 400))

check("the front page goes to the app", (c.get("/").status_code, c.get("/").headers.get("location")), (303, "/app"))
check("a change sent by another website is refused", c.post("/api/settings", json={}, headers={"Origin": "https://evil.example"}).status_code, lambda s: s in (403, 405))
check("a video lookup with path tricks finds nothing", c.get("/api/jobs/..%2F..%2Fx").status_code, 404)
check("a guessed clip address finds nothing", c.get("/media/20260101-000000-abcdef1234/clip01.mp4").status_code, 404)
check("a new copy offers the tour", c.get("/api/status").json()["tour"], True)
c.put("/api/settings", json={"tour_done": True}, headers=ORIGIN)
check("...once", c.get("/api/status").json()["tour"], False)

# ---- the page's cheap check
s1 = c.get("/api/sync").json()
check("first sync sends everything", sorted(s1), ["accounts", "ai", "creators", "jobs", "unread", "v"])
s2 = c.get("/api/sync", params={"v": s1["v"]}).json()
check("second sync says nothing changed", s2, {"v": s1["v"]})
c.post("/api/creators", json={"name": "Sync Test"}, headers=ORIGIN)
s3 = c.get("/api/sync", params={"v": s1["v"]}).json()
check("sync notices a new creator", [x["name"] for x in s3.get("creators", [])], ["Sync Test"])

# ---- bad options
for bad in ({"range_start": -5}, {"range_start": 50, "range_end": 10}, {"quality": "abc"}, {"range_end": "NaN"}):
    check(f"options {bad} refused", c.post("/api/jobs", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "options": bad}, headers=ORIGIN).status_code, 400)
check("non-video site refused", c.post("/api/jobs", json={"url": "http://169.254.169.254/latest/meta-data"}, headers=ORIGIN).status_code, 400)
check("look-alike host refused", c.post("/api/jobs", json={"url": "https://youtube.com.evil.example/watch?v=1"}, headers=ORIGIN).status_code, 400)
check("user@host trick refused", c.post("/api/jobs", json={"url": "https://youtube.com@127.0.0.1/x"}, headers=ORIGIN).status_code, 400)
check("no jobs were created by any of that", c.get("/api/jobs").json(), [])
check("upload of a non-video refused", c.post("/api/upload", files={"file": ("a.exe", b"MZ" + b"0" * 1000, "application/octet-stream")}, headers=ORIGIN).status_code, 400)

# ---- caching: a browser that already has the current copy gets "not modified", never a stale or shared private page
for path, who in (("/app", c), ("/brand/favicon.svg", c)):
    r1 = who.get(path)
    tag = r1.headers.get("etag", "")
    r2 = who.get(path, headers={"If-None-Match": tag})
    check(f"{path} is not re-sent when unchanged", (r1.status_code, bool(tag), r2.status_code, len(r2.content)), (200, True, 304, 0))
    check(f"{path} is sent again when the copy is old", who.get(path, headers={"If-None-Match": '"something-else"'}).status_code, 200)
check("the app page is never kept by a shared cache", "private" in c.get("/app").headers.get("cache-control", ""), True)
check("API answers are never cached", c.get("/api/status").headers.get("cache-control"), "no-store")

check("redirects are never cached", c.get("/", follow_redirects=False).headers.get("cache-control"), "private, no-store")
check("a missing file is never cached", c.get("/brand/nope.png").headers.get("cache-control"), "private, no-store")

# ---- throttles
codes = [c.put("/api/creators/sync-test", json={"min_score": 50}, headers=ORIGIN).status_code for _ in range(65)]
check("creator edits are throttled", (codes[0], codes[-1]), (200, 429))

print("\n%d failed" % len(fails) if fails else "\nALL PASSED")
sys.exit(1 if fails else 0)
