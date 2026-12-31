"""Several AI services: saved in an order, one handing over to the next, one picked for a video, keys kept apart."""
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

os.environ["SUDOCLIP_DATA"] = tempfile.mkdtemp(prefix="peakcut-services-")
for k in ("SUDOCLIP_AI_KEY", "SUDOCLIP_AI_KEY_FILE", "SUDOCLIP_AI_MODELS", "SUDOCLIP_AI_PROVIDER", "SUDOCLIP_AI_BASE_URL", "DATABASE_URL"):
    os.environ[k] = ""
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient  # noqa: E402

from studio import ai, auth, brain, config, ctx, db, jobs, server, usage  # noqa: E402

db.init()

fails = 0


def check(name, got, want=True):
    global fails
    if got != want:
        fails += 1
    print(("PASS " if got == want else "FAIL ") + name + ("" if got == want else f"  got {got!r}, wanted {want!r}"))


class Resp:
    def __init__(self, status, body):
        self.status_code, self.body, self.text, self.headers = status, body, json.dumps(body), {}

    def json(self):
        return self.body


asked, down = [], {}


def post(url, json=None, headers=None, timeout=None):  # noqa: A002 - httpx's own name
    host = url.split("/")[2]
    asked.append((host, (headers or {}).get("Authorization", "")))
    if host in down:
        return Resp(*down[host])
    return Resp(200, {"choices": [{"message": {"content": '{"items": ["ok"]}'}}], "usage": {"prompt_tokens": 2, "completion_tokens": 1}})


c = TestClient(server.app, base_url="http://127.0.0.1:8765")
H = {"Origin": "http://127.0.0.1:8765"}
put = lambda **b: c.put("/api/ai", json=b, headers=H)  # noqa: E731
K1, K2, K3 = "sk-first-key-000000001111", "sk-second-key-00000002222", "sk-third-key-000000003333"
hosts = lambda: [h for h, _k in asked]  # noqa: E731
ONE, TWO, THREE = "api.groq.com", "api.openai.com", "mine.example"

# ---- the file from before there could be several
f = config.DATA_DIR / "ai.json"
f.write_text(json.dumps({"provider": "groq", "models": ["m1"], "base_url": "", "key": K1}), encoding="utf-8")
got = c.get("/api/ai").json()
check("the service saved before is the first in the list", [(s["name"], s["has_key"], s["ready"]) for s in got["services"]], [("Groq", True, True)])
check("only looking does not rewrite the file", "services" in json.loads(f.read_text()), False)

# ---- adding
b = put(id="new", provider="openai", models="m2", key=K2).json()
check("a second one is added, after the first", [s["name"] for s in b["services"]], ["Groq", "OpenAI"])
check("the first keeps its key", json.loads(f.read_text())["services"][0]["key"], K1)
check("an older SudoClip can still read the file", json.loads(f.read_text())["key"], K1)
r = put(id="new", provider="custom", name="Mine", models="m3", base_url=f"https://{THREE}/v1", key=K3).json()
one, two, three = (s["id"] for s in r["services"])
check("a custom one has its own name", r["services"][2]["name"], "Mine")
check("no key is ever sent to the page", any(k in t for k in (K1, K2, K3) for t in (json.dumps(r), c.get("/api/ai").text, c.get("/api/status").text)), False)
r = put(id="new", provider="openai", models="m2", key=K2).json()
check("two of the same service are told apart", r["services"][3]["name"], "OpenAI 2")
check("one can be deleted", [s["id"] for s in c.delete("/api/ai/services/" + r["id"], headers=H).json()["services"]], [one, two, three])
check("one that isn't there says so", c.delete("/api/ai/services/nope", headers=H).status_code, 404)

# ---- a key only goes to the address it was saved for
r = put(id=three, provider="custom", models="m3", base_url="https://other.example/v1")
check("a new address needs the key again", (r.status_code, "paste the key again" in r.json()["detail"]), (400, True))
seen = []
with patch.object(ai.httpx, "get", side_effect=lambda url, headers=None, **k: seen.append(headers) or Resp(200, {"data": [{"id": "m"}]})):
    c.post("/api/ai/models", json={"id": three, "provider": "custom", "base_url": "https://other.example/v1"}, headers=H)
    c.post("/api/ai/models", json={"id": three, "provider": "custom", "base_url": f"https://{THREE}/v1"}, headers=H)
    c.post("/api/ai/models", json={"id": "new", "provider": "groq"}, headers=H)
check("nor is it sent there to list the models", seen, [{}, {"Authorization": f"Bearer {K3}"}, {}])

uid = auth.local_user().id
waits, REAL_SLEEP = [], brain.time.sleep
ctx.set_uid(uid)
ask = lambda: brain.ask_ai("hi", purpose="test")[1]  # noqa: E731
with patch.object(ai.httpx, "post", side_effect=post), patch.object(brain.time, "sleep", side_effect=lambda s: waits.append(s) if threading.current_thread() is threading.main_thread() else REAL_SLEEP(s)):
    check("the first in the list is asked", (ask(), asked), ("m1", [(ONE, f"Bearer {K1}")]))

    # ---- handing over
    asked.clear(); down[ONE] = (429, {"error": "rate limit"})
    check("one at its limit hands over to the next, with that one's key", (ask(), asked[-1]), ("m2", (TWO, f"Bearer {K2}")))
    asked.clear()
    check("for a few minutes it is asked last", (ask(), hosts()), ("m2", [TWO]))
    check("the page says which one has trouble", [bool(s["problem"]) for s in c.get("/api/ai").json()["services"]], [True, False, False])
    check("but there is no warning while one answers", ai.problem["text"], "")
    check("no waiting while another can answer", waits, [])
    down[TWO] = (401, {"error": "bad key"}); asked.clear()
    check("two failing: the third answers", ask(), "m3")
    down[THREE] = (500, {"error": "down"})
    ai._trouble.clear(); down[ONE] = (401, {"error": "bad"})
    said = ""
    with patch.object(brain.time, "sleep"):
        try:
            ask()
        except RuntimeError as e:
            said = str(e)
    check("none answering: each one's reason is given", [n in said for n in ("Groq", "OpenAI", "Mine")], [True] * 3)
    check("and then there is a warning", bool(ai.problem["text"]))
    down.clear()
    check("any one that works lets a video start", brain.require_ai(), None)
    ai._trouble.clear()

    # ---- picked for one video
    asked.clear(); usage.set_context(None, "", {"ai": three})
    check("the one picked for a video is asked first", (ask(), hosts()), ("m3", [THREE]))
    down[THREE] = (500, {}); asked.clear()
    check("and hands over when it fails", (ask(), hosts()), ("m1", [THREE, ONE]))
    down.clear(); ai._trouble.clear()
    ran = []
    t = threading.Thread(target=lambda: (ctx.set_uid(uid), usage.set_context(None, ""), ran.append(ask()))); t.start(); t.join()
    check("another thread's video is not touched by it", ran, ["m1"])
    usage.set_context(None, "", {"ai": "deleted"})
    check("a picked one that is gone is skipped", ask(), "m1")
    usage.set_context(None, "")

    # ---- order, on and off
    r = c.put("/api/ai/services", json={"services": [{"id": two, "on": True}, {"id": one, "on": False}]}, headers=H).json()
    check("moved and switched off; one not mentioned stays", [(s["id"], s["on"]) for s in r["services"]], [(two, True), (one, False), (three, True)])
    check("one that is off is not asked", ask(), "m2")
    check("nor offered", [p["id"] for p in c.get("/api/status").json()["ai"]["services"]], [two, three])
    asked.clear()
    r = c.post("/api/ai/test", json={"id": three}, headers=H).json()
    check("each can be tested by itself", (r["ok"], r["name"], hosts()), (True, "Mine", [THREE]))

check("the choice is one of a video's options", jobs.clean_options({"ai": three}), {"ai": three})
for i in range(ai.MAX_SERVICES - 3):
    put(id="new", provider="ollama", models="x")
check("there is an end to the list", put(id="new", provider="ollama", models="x").status_code, 400)
for s in c.get("/api/ai").json()["services"]:
    c.delete("/api/ai/services/" + s["id"], headers=H)
check("all deleted: not set up", (c.get("/api/ai").json()["ready"], c.get("/api/ai").json()["services"]), (False, []))
print("all good" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
