"""Storage: said plainly when the disk is full, deleting the full videos (the clips stay), trying a failed video again,
and a move of the folder chosen in an older SudoClip. Uses its own temporary folders; nothing else is touched."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
base = Path(tempfile.mkdtemp(prefix="pc-stor-"))
old, new, pointer = base / "old-data", base / "bigger drive" / "SudoClip", base / "storage.json"
os.environ.pop("SUDOCLIP_DATA", None); os.environ.pop("SUDOCLIP_MODELS", None)
os.environ.update(DATABASE_URL="", SUDOCLIP_STORAGE_FILE=str(pointer), SUDOCLIP_PUBLIC_URL="http://127.0.0.1:8765")
pointer.write_text(json.dumps({"path": str(old)}))
sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from studio import config, db, load, server, storage
db.init()
fails = []
def check(n, got, want=True):
    if isinstance(want, tuple) and any(callable(w) for w in want):
        ok = len(got) == len(want) and all(w(g) if callable(w) else g == w for g, w in zip(got, want))
    else:
        ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

check("the folder chosen in the dashboard is the one in use", (config.DATA_DIR, config.DATA_FROM), (old, "chosen"))
(old / "users" / "u_local" / "jobs" / "job1").mkdir(parents=True)
(old / "users" / "u_local" / "jobs" / "job1" / "clip01.mp4").write_bytes(b"v" * 5000)
c = TestClient(server.app, base_url="http://127.0.0.1:8765")
ORIGIN = {"Origin": "http://127.0.0.1:8765"}

# ---- what the Storage page shows
storage._used["at"] = 0
s = c.get("/api/storage").json()
check("it shows how much SudoClip uses and the room on the disk, and no folder", (storage.used_bytes(), s["free_gb"] > 0, "path" in s, s["videos"]),
      (lambda n: n >= 5000, True, False, []))

# ---- a full drive is explained, not just refused
load._state.update(disk_free=0.4, at=10 ** 12)
load._started = True
r = c.post("/api/jobs", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}, headers=ORIGIN)
check("a full drive says which drive, how much is left, and what to do", (r.status_code, all(x in r.json()["detail"] for x in ("almost full", "GB free", "Delete downloaded videos"))), (507, True))
check("the dashboard is told too", c.get("/api/status").json()["disk_full"], True)
load._state.update(disk_free=99.0)

# ---- deleting the full videos: the clips stay
import time
from studio import auth, creators, ctx, jobs
uid = auth.local_user().id


def video(kind="url", clips=1, status="done", **more):
    with ctx.as_user(uid):
        j = jobs.create({"type": kind, "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "name": "v.mp4"}, {}, enqueue=False)
        d = Path(j["dir"]); (d / "clips").mkdir()
        (d / "source.mp4").write_bytes(b"v" * 9000); (d / "source.mp4.part").write_bytes(b"p" * 500)
        for i in range(clips):
            piece = d / "clips" / f"clip{i}.src.mp4"; piece.write_bytes(b"s" * 100); (d / "clips" / f"clip{i}.mp4").write_bytes(b"c" * 100)
            j["clips"].append({"id": f"clip{i}", "status": "done", "start": 0, "end": 10, "file": f"clip{i}.mp4", "src": str(piece)})
        j.update(status=status, title="A video", source_path=str(d / "source.mp4"), **more); jobs.save(j)
        return j, d


made, bare, busy, up = video(), video(clips=0), video(status="running"), video("file")
gone = config.user_dir(uid) / "jobs" / "20250101-000000-aaaaaaaaaa"; gone.mkdir(parents=True)
(gone / "source.mp4").write_bytes(b"g" * 20000); (gone / "clip.mp4").write_bytes(b"c")
rows = c.get("/api/storage").json()["videos"]
check("a folder made just now is not called left over", len(rows), 4)
os.utime(gone, (time.time() - 7200,) * 2)
rows = {r["id"]: r for r in c.get("/api/storage").json()["videos"]}
check("every full video is listed with its size, and files left over from a lost one", (rows[made[0]["id"]]["bytes"], rows[made[0]["id"]]["clips"], rows[gone.name].get("leftover")), (9500, 1, True))
check("a video being made is marked as in use", (rows[busy[0]["id"]]["busy"], rows[made[0]["id"]]["busy"]), (True, False))
drop = lambda body: c.post("/api/storage/delete", json=body, headers=ORIGIN)  # noqa: E731
check("nothing picked", (drop({}).status_code, drop({"ids": []}).status_code), (400, 400))
check("from another website", c.post("/api/storage/delete", json={"ids": [made[0]["id"]]}, headers={"Origin": "https://evil.example"}).status_code, 403)
check("path tricks and unknown ids delete nothing", drop({"ids": ["../..", "..", "nope"]}).json(), {"started": 0})
check("all but the one in use are taken on", drop({"ids": list(rows)}).json(), {"started": 4})
for _ in range(100):
    if len(c.get("/api/storage").json()["videos"]) == 1: break
    time.sleep(0.05)
check("the full videos are gone, unfinished downloads too", [sorted(f.name for f in d.glob("source.*")) for _, d in (made, bare, up)], [[], [], []])
check("the clips and their own few seconds stay", sorted(f.name for f in (made[1] / "clips").iterdir()), ["clip0.mp4", "clip0.src.mp4"])
check("the one in use is untouched", (busy[1] / "source.mp4").is_file())
check("only the video goes from a left-over folder", sorted(f.name for f in gone.iterdir()), ["clip.mp4"])

# ---- trying a failed video again
queued = []
jobs._q.put = lambda item, user=None: queued.append(item[1])
server._need_ai = lambda: None
retry = lambda j: c.post(f"/api/jobs/{j['id']}/retry", json={}, headers=ORIGIN)  # noqa: E731
busy[0].update(status="done")
check("only a failed video can be tried again", retry(made[0]).status_code, 409)
made[0].update(status="error", error="Broken", cancel_asked=True)
r = retry(made[0])
check("a failed video goes back in the line, its clips kept", (r.status_code, r.json()["status"], r.json()["error"], len(r.json()["clips"]), made[0].get("resume"), "cancel_asked" in made[0]),
      (200, "queued", None, 1, True, False))
bare[0].update(status="error", error="Broken"); retry(bare[0])
check("one with no clips starts over", (queued, bare[0].get("resume")), ([made[0]["id"], bare[0]["id"]], None))
up[0].update(status="error", error="Broken")
check("an upload whose file is gone says so", (retry(up[0]).status_code, "Upload the video again" in retry(up[0]).json()["detail"]), (409, True))
bare[0].update(status="error"); jobs._active.add(bare[0]["id"])
check("one still stopping waits", retry(bare[0]).status_code, 409)

pointer.write_text(json.dumps({"path": str(new), "move_from": str(old)}))      # a move chosen in an older SudoClip
db.engine.dispose()

# ---- the next start: everything moves, then SudoClip carries on from the new folder
env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
code = "from studio import config; print('USING', config.DATA_DIR)"
out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, encoding="utf-8", errors="replace")
check("the next start uses the new folder", f"USING {new.resolve()}" in out.stdout)
check("the clips were moved there", (new / "users" / "u_local" / "jobs" / "job1" / "clip01.mp4").read_bytes() == b"v" * 5000)
check("the database went with them", (new / "peakcut.db").is_file())
check("nothing is left in the old place", not old.exists() or not any(old.iterdir()))
check("the move is done once", json.loads(pointer.read_text()), {"path": str(new.resolve())})
out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, encoding="utf-8", errors="replace")
check("a later start changes nothing", ("Moving" in out.stdout, f"USING {new.resolve()}" in out.stdout), (False, True))

print("ALL PASSED" if not fails else f"{len(fails)} failed")
import shutil; shutil.rmtree(base, ignore_errors=True)
sys.exit(1 if fails else 0)
