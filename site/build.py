#!/usr/bin/env python3
"""Build the public game: plain files for any static site. No server, no token, no way to give orders.

python3 site/build.py [--ideas https://address-of-the-idea-box] [--out folder]
"""
import argparse
import json
import shutil
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--ideas", default="", help="address of the idea box; without it visitors can only play")
ap.add_argument("--out", type=Path, default=ROOT / "dist" / "office")
args = ap.parse_args()
u = urlsplit(args.ideas)
if args.ideas and not (u.netloc and (u.scheme == "https" or u.hostname == "127.0.0.1")) or set(args.ideas) & set("\"'<>; "):
    ap.error("the idea box needs an https:// address")

page = (ROOT / "room" / "index.html").read_text()


def swap(old, new):
    global page
    if old not in page:
        raise SystemExit(f"room/index.html has changed, not found: {old}")
    page = page.replace(old, new)


csp = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src 'self'; "
       f"connect-src {u.scheme + '://' + u.netloc if args.ideas else chr(39) + 'none' + chr(39)}; base-uri 'none'; form-action 'none'")
swap("<head>", f'<head>\n<meta http-equiv="Content-Security-Policy" content="{csp}">')
swap("const PUBLIC = null;", f"const PUBLIC = {json.dumps({'ideas': args.ideas})};")
swap("__TOKEN__", "")
swap("url(/fonts/", "url(fonts/")
args.out.mkdir(parents=True, exist_ok=True)
(args.out / "index.html").write_text(page)
shutil.copytree(ROOT / "room" / "fonts", args.out / "fonts", dirs_exist_ok=True)
print(f"ready: {args.out}")
