"""Analytics: totals, days, accounts and posts of what was posted, with the numbers YouTube and Instagram give. Nothing
leaves this machine: both are replaced by stand-ins."""
import os, sys, tempfile, time
os.environ["SUDOCLIP_DATA"] = tempfile.mkdtemp(prefix="pc-ana-")
os.environ.update(DATABASE_URL="", SUDOCLIP_LOGIN="0", SUDOCLIP_PUBLIC_URL="http://127.0.0.1:8765")
sys.path.insert(0, ".")
from fastapi.testclient import TestClient   # noqa: E402
from people import person   # noqa: E402
from studio import accounts, auth, ctx, db, posting, server   # noqa: E402
db.init()
fails = []


def check(n, got, want=True):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


class R:
    def __init__(self, body, code=200):
        self.body, self.status_code, self.text, self.headers = body, code, str(body), {}

    def json(self):
        return self.body


def get(url, params=None, **kw):
    if "youtube" in url:
        return R({"items": [{"id": "v1", "statistics": {"viewCount": "1200", "likeCount": "90", "commentCount": "7"}},
                            {"id": "v2", "statistics": {"viewCount": "300"}},
                            {"id": "abcdefghijk", "statistics": {"viewCount": "55"}}]})      # v2 hides its likes and comments
    if "insights" in url and "ok" in url:
        return R({"data": [{"name": k, "values": [{"value": v}]} for k, v in (("views", 500), ("likes", 40), ("comments", 3))]})
    return R({"error": "no"}, 400)


accounts.httpx.get, accounts._yt_token, accounts._ig_token = get, lambda a: "t", lambda a: "t"
me, other, now, DAY = auth.local_user(), person("b@example.com"), time.time(), 86400


def post(i, account, platform, remote, days_ago, status="posted", user=me.id):
    return {"id": i, "user": user, "job": "j", "clip": i, "creator": None, "account": account, "account_name": account.upper(), "platform": platform,
            "status": status, "due_at": now - days_ago * DAY, "posted_at": now - days_ago * DAY, "title": i, "url": "", "remote_id": remote, "views": None}


with ctx.as_user(me.id):
    accounts._put({"id": "yt", "platform": "youtube", "name": "YT", "added": now}); accounts._put({"id": "ig", "platform": "instagram", "name": "IG", "user_id": "1", "added": now})
zer = {**post("z", "gone", "youtube", "zernio-id", 40), "via": "zernio", "url": "https://www.youtube.com/shorts/abcdefghijk"}
posting._posts[:] = [zer, post("a", "yt", "youtube", "v1", 0), post("b", "yt", "youtube", "v2", 2), post("c", "ig", "instagram", "ok", 1), post("d", "ig", "instagram", "bad", 1),
                     post("old", "yt", "youtube", "v9", 20), post("f", "yt", "youtube", "", 1, "failed"), post("x", "yt", "youtube", "v1", 0, user=other.id)]
cl = TestClient(server.app, base_url="http://127.0.0.1:8765")
H = {"Origin": "http://127.0.0.1:8765"}
before = cl.get("/api/analytics?days=7").json()
check("before any number has come in, totals say so instead of 0", (before["total"]["views"], before["total"]["posts"]), (None, 4))
check("the numbers can be asked for now", cl.post("/api/analytics/refresh", headers=H).status_code, 200)
d = cl.get("/api/analytics?days=7").json()
check("views, likes and comments are added up", {k: d["total"][k] for k in ("posts", "views", "likes", "comments")}, {"posts": 4, "views": 2000, "likes": 130, "comments": 10})
check("the average leaves out posts with no number yet", d["total"]["average"], 667)
check("a failed post is counted on its own", d["failed"], 1)
check("one row a day, today last", (len(d["daily"]), d["daily"][-1]["day"], d["daily"][-1]["views"]), (7, time.strftime("%Y-%m-%d"), 1200))
check("accounts by views", [(a["name"], a["posts"], a["views"]) for a in d["accounts"]], [("YT", 2, 1500), ("IG", 2, 500)])
check("a number a channel hides stays empty", next(p for p in d["posts"] if p["id"] == "b")["likes"], None)
check("a longer range takes in older posts", cl.get("/api/analytics?days=30").json()["total"]["posts"], 5)
check("a Short posted through Zernio is counted with the owner's own YouTube sign-in", next(p for p in cl.get("/api/analytics?days=90").json()["posts"] if p["id"] == "z")["views"], 55)
check("any other range falls back to 30 days", cl.get("/api/analytics?days=99999").json()["days"], 30)
check("nobody else's posts are in it", "x" in [p["id"] for p in d["posts"]], False)
print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
import shutil; shutil.rmtree(os.environ["SUDOCLIP_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
