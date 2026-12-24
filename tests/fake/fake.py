"""Stand-ins for Claude Code and the GitHub CLI: real programs on every system, without accounts and network."""
import json
import sys
import time
from pathlib import Path

HERE = Path.home() / "fake-github.json"   # the test gives the game its own home folder
ISSUE = {"number": 1, "title": "Крэш на пустом списке", "body": "total([]) падает", "url": "https://github.com/me/calc/issues/1",
         "labels": [], "assignees": [], "state": "OPEN", "comments": [], "author": {"login": "me"}}


def option(name):
    return next((a.split("=", 1)[1] if "=" in a else sys.argv[i + 1]
                 for i, a in enumerate(sys.argv) if a == name or a.startswith(name + "=")), None)


def say(value):
    sys.stdout.buffer.write((json.dumps(value, ensure_ascii=False) + "\n").encode())
    sys.stdout.flush()


def claude():
    if sys.argv[1:3] == ["auth", "status"]:
        return say({"loggedIn": True})
    task = sys.stdin.buffer.read().decode()
    assert "Крэш на пустом списке" in task, "the task has arrived broken"
    team = json.loads(option("--agents"))
    assert "Лёва" in team[option("--agent")]["prompt"] and "осторожно" in team[option("--agent")]["prompt"], "wrong instructions"
    code = Path("calc.py").read_text(encoding="utf-8")
    Path("calc.py").write_text(code.replace("len(items)", "max(len(items), 1)"), encoding="utf-8")
    Path("run.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8", newline="\n")
    say({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1", "name": "Agent",
                                                         "input": {"subagent_type": "boss", "description": "проверка"}}]}})
    time.sleep(1)
    say({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1", "content": "ok"}]}})
    say({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.01,
         "result": "Починил деление на ноль.\n\n=== PULL REQUEST ===\nHandle an empty list\n\nReturns 0."})


def gh():
    what = " ".join(sys.argv[1:3])
    if what == "repo view":
        say({"nameWithOwner": "me/calc", "viewerPermission": "ADMIN", "defaultBranchRef": {"name": "main"},
             "visibility": "PRIVATE", "isArchived": False, "hasIssuesEnabled": True, "description": "Калькулятор"})
    elif what == "issue list":
        say([ISSUE])
    elif what == "issue view":
        say(ISSUE)
    elif what == "api user":
        say({"id": 7, "login": "me"})
    elif what == "pr list":
        say([])
    elif what == "pr create":
        HERE.write_text(json.dumps({k: option("--" + k) for k in ("head", "title", "body")}), encoding="utf-8")
        print("https://github.com/me/calc/pull/2")
    elif what != "auth status":
        sys.exit("unknown command: " + what)
