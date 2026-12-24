"""One task from the board to a pull request, on a real server. No accounts, no network.

    pip install ./tests/fake && python tests/test_game.py
"""
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

print = functools.partial(print, flush=True)
ROOT, PORT = Path(__file__).resolve().parent.parent, "8799"
URL = f"http://127.0.0.1:{PORT}"


def ask(path, data=None):
    body = None if data is None else json.dumps(data).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + path, body, {"X-Office-Token": token}), timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise AssertionError(f"{path}: {e.read().decode()}")


def wait(what, check, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if got := check():
                print("ok  ", what, flush=True)
                return got
        except OSError:
            pass
        time.sleep(.3)
    raise AssertionError("too long: " + what)


def git(*args, cwd=None):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=cwd, check=True,
                          capture_output=True, encoding="utf-8").stdout


token = ""
tmp = Path(tempfile.mkdtemp(prefix="tiny office "))   # with a space, as in many home folders
game, home, seed = tmp / "game", tmp / "дом", tmp / "seed"
shutil.copytree(ROOT, game, ignore=shutil.ignore_patterns(".git", "data", "dist", "settings.toml", "__pycache__", "build", "*.egg-info"))
home.mkdir()
seed.mkdir()
(seed / "calc.py").write_text("def total(items):\n    return sum(items) / len(items)\n", encoding="utf-8")
git("init", "-q", "-b", "main", cwd=seed)
git("add", "-A", cwd=seed)
git("commit", "-q", "-m", "start", cwd=seed)
git("clone", "-q", "--bare", str(seed), str(tmp / "me" / "calc.git"))
(game / "settings.toml").write_text(f'git_url = "{tmp.as_posix()}/{{}}.git"\nboss = "Аня"\n', encoding="utf-8")

env = os.environ | {"NO_BROWSER": "1", "GAME_PORT": PORT, "HOME": str(home), "USERPROFILE": str(home)}
log = open(tmp / "server.log", "w+", encoding="utf-8", errors="replace")
server = subprocess.Popen([sys.executable, str(game / "game.py")], cwd=tmp, env=env, stdout=log, stderr=log)
try:
    page = wait("the page opens", lambda: urllib.request.urlopen(URL, timeout=5).read().decode())
    token = re.search(r'const TOKEN = "([^"]+)"', page)[1]
    tools = ask("/api/setup", {})["tools"]
    assert all(t["found"] and t["ok"] for t in tools), tools
    assert ask("/state")["boss"] == "Аня"
    print("ok   programs and settings are found")

    old = ask("/api/agents", {})["tester"]
    ask("/api/teach", {"who": "tester", "title": old["title"], "model": "haiku", "text": old["text"] + "\nРаботай осторожно."})
    ask("/api/connect", {"link": "https://github.com/me/calc"})
    ask("/api/hours", {"hours": {w: ["night", "morning", "day", "evening"] for w in ("boss", "coder", "tester", "courier")}})
    ask("/api/order-read", {"repo": "me/calc", "num": 1})
    ask("/api/order", {"repo": "me/calc", "num": 1, "who": "tester"})
    print("ok   the task is taken")

    seen = set()

    def finished():
        s = ask("/state")
        seen.update(e["stage"] for e in s["events"])
        o = next(o for o in s["orders"] if o["num"] == 1)
        assert o["status"] != "blocked", json.dumps(ask("/api/order-read", {"repo": "me/calc", "num": 1}), ensure_ascii=False)
        return o["status"] == "review" and o["pr"] and not s["busy"] and o
    order = wait("the pull request is sent", finished, 60)
    assert "helper" in seen, seen
    sent = json.loads((home / "fake-github.json").read_text(encoding="utf-8"))
    assert sent["title"] == "Handle an empty list" and order["pr"].endswith("/pull/2"), sent
    code = git("show", f"{sent['head'].split(':')[-1]}:calc.py", cwd=tmp / "me" / "calc.git")
    assert "max(len(items), 1)" in code, code
    assert git("log", "-1", "--format=%ae", sent["head"].split(":")[-1], cwd=tmp / "me" / "calc.git").strip() == "7+me@users.noreply.github.com"
    print("ok   the change is in the branch, the helper was seen, no real e-mail")

    # stopping programs and the lock, the parts that differ most between systems
    probe = """
import subprocess, sys, time
import dispatcher as d, system
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
assert system.alive(p.pid) and p.poll() is None
system.kill_tree(p); p.wait(10)
assert not system.alive(p.pid) and not system.alive(None)
a, b = open(d.DATA / "probe", "w"), open(d.DATA / "probe", "w")
assert system.lock(a) and not system.lock(b)
start = time.time()
try:
    d.run_limited([sys.executable, "-c", "import time; time.sleep(60)"], d.ROOT, "", 0.03)
    raise SystemExit("no timeout")
except d.Blocked:
    assert time.time() - start < 20
system.stay_awake(True); time.sleep(1); system.stay_awake(False)
"""
    r = subprocess.run([sys.executable, "-c", probe], env=env | {"PYTHONPATH": str(game / "office"), "PYTHONUTF8": "1"},
                       capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, r.stderr
    print("ok   timeouts, locks and sleep")
except BaseException:
    log.seek(0)
    print("--- server\n" + log.read()[-3000:])
    for f in sorted((game / "data").rglob("*.log")):
        print(f"--- {f.name}\n" + f.read_text(encoding="utf-8", errors="replace")[-4000:])
    raise
finally:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True)
    server.kill()
    server.wait()
