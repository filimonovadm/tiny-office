"""Issues from connected repositories: other people's projects and the boss's own.

An order lives on this computer: the resident commits to a local copy, the boss reads the changes,
and only the button "Send" shows anything to the world, as a pull request.
"""
import json
import re
import threading
import time

import dispatcher as d

LIMIT = 8
FIELDS = "number,title,url,labels,assignees,author"
LINK = re.compile(r"(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)?"
                  r"([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+?)(?:\.git)?(?:/issues/(\d+)|/.*|#(\d+))?")
EASY = {"good first issue", "good-first-issue", "help wanted", "help-wanted"}
SIGN = ("\n\n---\n*Written by an AI agent (Claude Code), reviewed and sent by a person. "
        "The project's tests were not run.*")
found = {}     # repo -> {"at", "issues", "error"}
read_by = {}   # "owner/name#1" -> the text the boss has seen; exactly this goes to the agent
shown = {}     # "owner/name#1" -> commit whose changes the boss has seen
asking, counting = threading.Lock(), threading.Lock()


class Refused(Exception):
    """A message for the person at the page."""


def key(repo, num):
    return f"{repo}#{num}"


def target(data):
    repo, num = data.get("repo"), data.get("num")
    if repo not in d.projects():
        raise Refused("Этот репозиторий не подключён")
    if type(num) is not int or num < 1:
        raise Refused("Неверный номер задачи")
    return repo, num


def load(repo, num):
    try:
        return json.loads(d.order_file(repo, num).read_text())
    except (OSError, ValueError):
        return None


def need(repo, num, *status):
    o = load(repo, num)
    if not o or o["status"] not in status:
        raise Refused("Состояние задачи изменилось, посмотрите ещё раз")
    return o


def patch(repo, num, **fields):
    d.save_json(d.order_file(repo, num), load(repo, num) | fields)


def saved(repo):
    """Orders of one repository, by number."""
    rows = {}
    for f in d.ORDERS.glob(repo.replace("/", "__") + "__*.json"):
        try:
            o = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if o["repo"] == repo:
            rows[o["num"]] = o
    return rows


def row(repo, i):
    names = {x["name"].lower() for x in i["labels"]}
    return {"repo": repo, "num": i["number"], "title": i["title"], "url": i["url"], "status": "none",
            "easy": bool(names & EASY), "taken": bool(i["assignees"])}


def fetch(repo):
    """The newest open issues plus those the boss has pointed at."""
    project = d.projects().get(repo)
    if not project:
        return
    try:
        rows = json.loads(d.sh("gh", "issue", "list", "-R", repo, "--state", "open", "--limit", "40", "--json", FIELDS))
        have = {i["number"] for i in rows}
        for num in project.get("pins", []):
            if num not in have:
                i = json.loads(d.sh("gh", "issue", "view", str(num), "-R", repo, "--json", FIELDS + ",state"))
                rows += [i] if i["state"] == "OPEN" else []
        found[repo] = {"at": time.time(), "issues": [row(repo, i) for i in rows], "error": None}
    except Exception as e:
        found[repo] = {"at": time.time(), "issues": found.get(repo, {}).get("issues", []), "error": str(e)[:150]}


def refresh():
    """Every repository at most once in five minutes, outside the request thread."""
    if not asking.acquire(blocking=False):
        return
    try:
        for repo in d.projects():
            if time.time() - found.get(repo, {}).get("at", 0) > 300:
                fetch(repo)
    finally:
        asking.release()


def state():
    rows, about = [], []
    for repo, p in d.projects().items():
        got, mine = found.get(repo), saved(repo)
        about.append({"repo": repo, "mine": p["mine"], "public": p["public"], "about": p["about"],
                      "loaded": bool(got), "error": got and got["error"]})
        rows += [{k: o.get(k) for k in ("repo", "num", "title", "url", "status", "who", "pr")} for o in mine.values()]
        rows += [i for i in (got or {}).get("issues", []) if i["num"] not in mine]
    return {"projects": about, "orders": rows}


won = {"at": 0, "list": None}   # merged pull requests of the residents, newest first; None: not known yet
BRANCH = re.compile(r"night/\d+-\d{8}-|issue-\d+-\d{8}-")
SERVICE = re.compile(r"^(Closes #|Fixes #|Written by |Static checks passed|No automatic checks|The code was not executed|- page )")


def wins(home):
    """What has really been accepted: GitHub knows better than this computer."""
    if time.time() - won["at"] < 300 or not counting.acquire(blocking=False):
        return
    try:
        rows, names = [], {r["name"]: who for who, r in d.RESIDENTS.items()}
        for repo in filter(None, [home, *d.projects()]):
            try:
                merged = json.loads(d.sh("gh", "pr", "list", "-R", repo, "--state", "merged", "--author", "@me", "--limit", "50",
                                         "--json", "number,title,body,url,mergedAt,headRefName"))
            except Exception:   # one unavailable repository keeps its old boxes
                rows += [w for w in won["list"] or [] if w["repo"] == repo]
                continue
            doers = {o.get("pr"): o["who"] for o in saved(repo).values()}
            for p in merged:
                if not BRANCH.match(p["headRefName"]):
                    continue
                lines = p["body"].split("\n---\n")[0].strip().splitlines()
                first = names.get((lines[2:3] or [""])[0].split(",")[0])
                text = "\n".join(x for x in lines if not SERVICE.match(x) and x.split(",")[0] not in names).strip()
                rows.append({"repo": repo, "num": p["number"], "title": p["title"], "text": re.sub(r"\n{3,}", "\n\n", text)[:2000],
                             "url": p["url"], "at": p["mergedAt"], "who": doers.get(p["url"]) or first})
        won.update(at=time.time(), list=sorted(rows, key=lambda w: w["at"], reverse=True))
    finally:
        counting.release()


def connect(data, home):
    m = LINK.fullmatch(str(data.get("link", "")).strip())
    if not m:
        raise Refused("Нужна ссылка вида github.com/владелец/проект")
    projects = d.projects()
    try:
        info = json.loads(d.sh("gh", "repo", "view", m[1], "--json", "nameWithOwner,viewerPermission,defaultBranchRef,"
                                                                   "visibility,isArchived,hasIssuesEnabled,description"))
    except d.Infra:
        raise Refused("Не нашёл такой репозиторий на GitHub, или к нему нет доступа")
    repo, branch = info["nameWithOwner"], (info["defaultBranchRef"] or {}).get("name")
    if home and repo.lower() == home.lower():
        raise Refused("Это сама игра, она уже подключена: вкладка «Комната»")
    if info["isArchived"] or not info["hasIssuesEnabled"] or not branch:
        raise Refused("Там нельзя работать: репозиторий в архиве, пустой или без issues")
    if repo not in projects and len(projects) >= LIMIT:
        raise Refused(f"Больше {LIMIT} репозиториев на доску не помещается. Отключите ненужный")
    pins = projects.get(repo, {}).get("pins", [])
    num = int(m[2] or m[3] or 0)
    projects[repo] = {"base": branch, "mine": info["viewerPermission"] in ("ADMIN", "MAINTAIN", "WRITE"),
                      "public": info["visibility"] == "PUBLIC", "about": (info["description"] or "")[:160],
                      "pins": [*pins, num][-10:] if num and num not in pins else pins}
    d.save_json(d.REPOS, projects)
    fetch(repo)
    if num and not any(i["num"] == num for i in found[repo]["issues"]):
        raise Refused(f"Репозиторий подключён, но открытого issue #{num} там нет")


def disconnect(data):
    """Forget the repository. Work already done stays in the orders folder and comes back when it is connected again."""
    repo, projects = data.get("repo"), d.projects()
    if repo not in projects:
        raise Refused("Этот репозиторий не подключён")
    if any(o["status"] in ("queued", "running") for o in saved(repo).values()):
        raise Refused("Там ещё есть работа. Дождитесь её или снимите с плана")
    del projects[repo]
    d.save_json(d.REPOS, projects)


def read(data):
    """The full text of an issue: the boss reads it before anybody works on it."""
    repo, num = target(data)
    o = load(repo, num)
    if not o:
        i = json.loads(d.sh("gh", "issue", "view", str(num), "-R", repo, "--json", "title,body,url,state,comments"))
        if i["state"] != "OPEN":
            raise Refused("Этот issue уже закрыт")
        o = read_by[key(repo, num)] = {
            "title": i["title"], "url": i["url"], "body": i["body"][:12000],
            "talk": [{"by": (c["author"] or {}).get("login", "?"), "text": c["body"][:1500]} for c in i["comments"][-8:]]}
    return {k: o.get(k) for k in ("title", "body", "talk", "words", "story", "why")} | {"draft": bool(o.get("draft"))}


def take(data):
    """The boss gives an issue to a resident."""
    repo, num = target(data)
    if data.get("who") not in d.RESIDENTS:
        raise Refused("Нет такого агента")
    o = load(repo, num)
    if o:
        need(repo, num, "queued", "running", "blocked")
        patch(repo, num, status="queued", who=data["who"])
    else:
        text = read_by.get(key(repo, num))
        if not text:
            raise Refused("Сначала прочитайте задачу: откройте её листочек")
        d.save_json(d.order_file(repo, num), {"repo": repo, "num": num, **text, "words": [], "status": "queued",
                                              "who": data["who"], "branch": None, "pr": None})
    return key(repo, num)


def create(data, title, body):
    """A new issue in the boss's own repository, taken at once."""
    repo = data.get("repo")
    if not d.projects().get(repo, {}).get("mine"):
        raise Refused("Новые задачи можно создавать только в своих репозиториях")
    url = d.sh("gh", "issue", "create", "-R", repo, f"--title={title}", f"--body={body}").splitlines()[-1]
    num = int(url.rsplit("/", 1)[1])
    read_by[key(repo, num)] = {"title": title, "url": url, "body": body, "talk": []}
    return take({"repo": repo, "num": num, "who": data.get("who")})


def clone(repo):
    return d.ROOT / "work" / repo.replace("/", "__") / "clone"


def check(data):
    repo, num = target(data)
    o = need(repo, num, "review")
    diff = d.git("diff", "--no-color", "--no-ext-diff", "--no-textconv", o["base"], o["sha"], cwd=clone(repo))
    shown[key(repo, num)] = o["sha"]
    p = d.projects()[repo]
    return {"repo": repo, "num": num, "helped": o.get("helped", []), "sha": o["sha"], "url": o["url"], "summary": re.sub(r"[*`#]", "", o["story"])[:3000],
            "letter": o["letter"], "pr": o["pr"] if published(o) else None, "diff": diff[:200_000], "cut": len(diff) > 200_000, "mine": p["mine"], "public": p["public"],
            "conflict": False}


def send(data):
    """The boss presses Send: exactly the commit that was shown."""
    repo, num = target(data)
    o = need(repo, num, "review")
    if o["sha"] != data.get("sha") or shown.get(key(repo, num)) != o["sha"]:
        raise Refused("Работа изменилась, откройте проверку заново")
    if not published(o):
        publish(repo, num, SIGN)
    patch(repo, num, status="sent")


def published(o):
    """Is this very version already in a pull request?"""
    return bool(o.get("pr")) and o.get("pr_sha") == o["sha"]


def publish(repo, num, sign):
    """The only place where an order leaves this computer. In the boss's own repositories the agent comes here by itself."""
    o = load(repo, num)
    head, to = o["branch"], repo
    if not d.projects()[repo]["mine"]:   # no right to write there: go through a copy in the boss's account
        fork = json.loads(d.sh("gh", "api", "-X", "POST", f"repos/{repo}/forks", "-F", "default_branch_only=true"))
        to, head = fork["full_name"], f"{fork['owner']['login']}:{o['branch']}"
    for left in (4, 3, 2, 1, 0):   # a new fork is ready only after a few seconds
        try:
            d.git("push", d.CFG["git_url"].format(to), f"{o['sha']}:refs/heads/{o['branch']}", cwd=clone(repo))
            break
        except d.Infra:
            if not left:
                raise
            time.sleep(3)
    body = f"{o['letter']['text']}\n\nFixes #{num}{sign}"
    try:
        url = d.sh("gh", "pr", "create", "-R", repo, "--base", o["into"], "--head", head,
                   f"--title={o['letter']['title']}", f"--body={body}").splitlines()[-1]
    except d.Infra as e:   # pressed twice or the answer was lost: the pull request is already there
        m = re.search(r"already exists:\s*(https://github\.com/\S+)", str(e))
        if not m:
            raise
        url = m[1]
    if o.get("pr") and o["pr"] != url:   # the returned version is replaced by the new one
        d.sh("gh", "pr", "close", o["pr"].rsplit("/", 1)[1], "-R", repo)
    patch(repo, num, pr=url, pr_sha=o["sha"])
    return url


def unqueue(data):
    """Take an order out of the queue. A returned work goes back to the boss's desk, a new one off the board."""
    repo, num = target(data)
    o = need(repo, num, "queued", "review", "blocked")
    if o["status"] == "queued" and o["words"] and o["branch"]:
        return patch(repo, num, status="review", words=o["words"][:-1])
    d.order_file(repo, num).unlink()


def send_back(data, words):
    repo, num = target(data)
    o = need(repo, num, "review")
    patch(repo, num, status="queued", words=[*o["words"], words])
    return key(repo, num)
