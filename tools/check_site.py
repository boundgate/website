#!/usr/bin/env python3
"""Check the generated site: every page has a title, a meta description and a canonical URL (pages marked
noindex excepted), internal links and assets resolve to files, and robots.txt and sitemap.xml are present and
list only existing pages. Standard library only; exits non-zero on the first run with problems."""
import os
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://boundgate.org"
SKIP_DIRS = {".git", ".github", "src", "tools", "node_modules"}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.in_title = False
        self.meta = {}
        self.canonical = None
        self.refs = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "title":
            self.in_title = True
        elif tag == "meta" and a.get("name"):
            self.meta[a["name"].lower()] = a.get("content", "")
        elif tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        for attr in ("href", "src"):
            if a.get(attr) and tag in ("a", "link", "script", "img", "source"):
                self.refs.append(a[attr])
        if a.get("srcset"):
            self.refs += [c.strip().split()[0] for c in a["srcset"].split(",") if c.strip()]

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def resolve(path):
    """URL path -> file in the repository, or None"""
    f = os.path.join(ROOT, unquote(path).lstrip("/"))
    if path.endswith("/"):
        f = os.path.join(f, "index.html")
    return f if os.path.isfile(f) else None


def main():
    problems = []
    pages = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        pages += [os.path.join(d, f) for f in files if f.endswith(".html")]
    titles = {}
    for f in sorted(pages):
        rel = os.path.relpath(f, ROOT)
        p = Page()
        p.feed(open(f, encoding="utf-8").read())
        noindex = "noindex" in p.meta.get("robots", "")
        if not p.title.strip():
            problems.append(f"{rel}: no <title>")
        if not noindex:
            if not p.meta.get("description", "").strip():
                problems.append(f"{rel}: no meta description")
            want = SITE + "/" + ("" if rel == "index.html" else rel[:-len("index.html")])
            if p.canonical != want:
                problems.append(f"{rel}: canonical {p.canonical!r}, expected {want!r}")
            if p.title in titles:
                problems.append(f"{rel}: same <title> as {titles[p.title]}")
            titles[p.title] = rel
        for ref in p.refs:
            u = urlsplit(ref)
            if u.scheme in ("mailto", "tel", "data"):
                continue
            if u.netloc and u.netloc != "boundgate.org":
                continue
            if not u.path:  # in-page anchor
                if u.fragment and u.fragment not in p.ids:
                    problems.append(f"{rel}: anchor #{u.fragment} not found")
                continue
            path = u.path if u.path.startswith("/") else "/" + os.path.relpath(
                os.path.join(os.path.dirname(rel), u.path), ".")
            if not resolve(path):
                problems.append(f"{rel}: link {ref} does not resolve")
    robots = os.path.join(ROOT, "robots.txt")
    if not os.path.isfile(robots) or f"Sitemap: {SITE}/sitemap.xml" not in open(robots).read():
        problems.append("robots.txt missing or without the Sitemap line")
    try:
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [e.text.strip() for e in ET.parse(os.path.join(ROOT, "sitemap.xml")).getroot().findall("s:url/s:loc", ns)]
        if not locs:
            problems.append("sitemap.xml lists no pages")
        for loc in locs:
            if not loc.startswith(SITE + "/") or not resolve(loc[len(SITE):]):
                problems.append(f"sitemap.xml: {loc} does not resolve to a page")
    except (OSError, ET.ParseError) as e:
        problems.append(f"sitemap.xml: {e}")
    for line in problems:
        print(line)
    print(f"{len(pages)} pages checked, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
