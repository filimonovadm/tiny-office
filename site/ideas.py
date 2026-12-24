"""The visitors' idea box: the only thing on the public site that can reach GitHub.

It can do one thing: write a visitor's text down as an issue labelled "guest". It cannot start work or
accept it, and the game refuses to work on such an issue until the boss has rewritten and approved it.

Runs as a Yandex Cloud Function or AWS Lambda (entry point: ideas.handler) or as a plain server:
python3 ideas.py. Settings come from the environment, see README.md.
"""
import base64
import json
import os
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone

API = os.environ.get("GITHUB_API", "https://api.github.com")
REPO, TOKEN = os.environ.get("IDEAS_REPO", ""), os.environ.get("GITHUB_TOKEN", "")
ORIGIN = os.environ.get("SITE_ORIGIN", "").rstrip("/")   # for example https://example.com
MAX_TEXT, PER_HOUR, MAX_OPEN, PAUSE = 500, 10, 30, 60    # one address: one idea a minute
MARK = "<!-- guest -->"
recent = {}   # address -> time; lives as long as this copy of the function


class Refused(Exception):
    def __init__(self, code, words):
        super().__init__(words)
        self.code = code


def github(method, path, data=None):
    req = urllib.request.Request(f"{API}/repos/{REPO}/{path}", method=method,
                                 data=json.dumps(data).encode() if data else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "User-Agent": "idea-box",
                                          "Accept": "application/vnd.github+json", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)


def clean(text):
    """Plain visible characters only: no control or invisible ones, no mentions, no markup."""
    text = "".join(" " if c in "\r\n\t" else c for c in text if c in "\r\n\t" or unicodedata.category(c)[0] != "C")
    for a, b in (("@", "＠"), ("<", "‹"), (">", "›"), ("`", "'"), ("[", "("), ("]", ")"), ("#", "№")):
        text = text.replace(a, b)
    return " ".join(text.split())


def take(raw, address):
    if len(raw) > 8000:
        raise Refused(413, "Слишком длинно")
    try:
        data = json.loads(raw)
        text, trap = data["text"], data.get("website")
        if not isinstance(text, str):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Refused(400, "Не получилось прочитать идею")
    if trap:   # people do not see this field, bots fill it in
        return
    text = clean(text)
    if len(text) < 5:
        raise Refused(400, "Расскажите чуть подробнее")
    if len(text) > MAX_TEXT:
        raise Refused(400, f"Не больше {MAX_TEXT} знаков")
    now = time.time()
    for key in [k for k, t in recent.items() if now - t > PAUSE]:
        del recent[key]
    if address in recent:
        raise Refused(429, "Одна идея в минуту. Подождите немного")
    guests = [i for i in github("GET", "issues?labels=guest&state=all&sort=created&direction=desc&per_page=100")]
    hour_ago = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if sum(i["created_at"] > hour_ago for i in guests) >= PER_HOUR or sum(i["state"] == "open" for i in guests) >= MAX_OPEN:
        raise Refused(429, "Ящик идей переполнен. Загляните позже")
    recent[address] = now
    short = text if len(text) <= 60 else text[:57].rstrip() + "..."
    github("POST", "issues", {"title": f"Гость: {short}", "body": f"{MARK}\n> {text}\n", "labels": ["guest"]})


def respond(method, origin, raw, address):
    """Returns (status, body). The same for every way of running."""
    try:
        if not (REPO and TOKEN and ORIGIN):
            raise Refused(500, "Ящик идей не настроен")
        if origin != ORIGIN:
            raise Refused(403, "Идеи принимаются только с сайта игры")
        if method == "OPTIONS":
            return 204, None
        if method != "POST":
            raise Refused(405, "Только POST")
        take(raw, address)
        return 200, {"ok": True}
    except Refused as e:
        return e.code, {"error": str(e)}
    except Exception as e:   # details go to the log, never to the visitor
        print("error:", type(e).__name__, getattr(e, "code", ""))
        return 502, {"error": "Не получилось передать идею. Попробуйте позже"}


def headers():
    return {"Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": ORIGIN, "Vary": "Origin",
            "Access-Control-Allow-Methods": "POST", "Access-Control-Allow-Headers": "Content-Type"}


def handler(event, context=None):
    where = event.get("requestContext") or {}
    http = where.get("http") or {}
    got = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8", "replace")
    code, body = respond(event.get("httpMethod") or http.get("method", ""), got.get("origin", ""), raw,
                         (where.get("identity") or http).get("sourceIp", "?"))
    return {"statusCode": code, "headers": headers(), "body": json.dumps(body, ensure_ascii=False) if body else ""}


def serve():
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Box(BaseHTTPRequestHandler):
        timeout = 10

        def answer(self):
            size = self.headers.get("Content-Length") or "0"
            raw = self.rfile.read(min(int(size) if size.isdigit() else 0, 8001)).decode("utf-8", "replace")
            code, body = respond(self.command, self.headers.get("Origin", ""), raw,
                                 self.headers.get("X-Real-IP") or self.client_address[0])
            out = json.dumps(body, ensure_ascii=False).encode() if body else b""
            self.send_response(code)
            for k, v in headers().items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        do_POST = do_OPTIONS = do_GET = answer

        def log_message(self, *a):   # visitors' addresses are not written down
            pass
    HTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8790"))), Box).serve_forever()


if __name__ == "__main__":
    serve()
