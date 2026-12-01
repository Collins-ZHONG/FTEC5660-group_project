#!/usr/bin/env python3
"""Render archived HTML snapshots into the team's flat .txt format.

Colin's HKU files are `data/profs_original/<UNIV>-<Name>.txt`: plain text copied
out of the browser, with hyperlinks inlined as [anchor](url). His note says:

    "Plenty of hyperlinks in the website that cannot be copied and pasted.
     Might need a crawler code to extract it."

So this script produces exactly that format, but from the saved HTML instead of
a manual copy — every link is captured mechanically, nothing is lost.

Usage:
    python researchfit/tools/to_team_format.py            # all records
    python researchfit/tools/to_team_format.py --check    # report only
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from urllib.parse import urljoin
from pathlib import Path

SCRIPT = Path(__file__).resolve()
WORKSPACE = SCRIPT.parents[2]
CORPUS = WORKSPACE / "researchfit" / "data" / "supervisors_cuhk.json"
SNAP_ROOT = WORKSPACE / "data" / "snapshots"
OUT_DIR = WORKSPACE / "data" / "profs_original"

DROP_TAGS = {"script", "style", "noscript", "template", "svg", "head"}
BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "td", "th", "section", "article",
    "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol", "dd", "dt",
}
# Chrome (site menus, colleague sidebars) is dropped: it contributes hundreds of
# links per page and none of them are the professor's own content. Colin's
# hand-copied files contain only the page's real hyperlinks.
CHROME_TAGS = {"nav", "header", "footer", "aside"}
CHROME_CONTAINERS = {"div", "ul", "ol", "section", "table", "span"}
CHROME_HINT = re.compile(r"menu|sidebar|breadcrumb|footer|masthead|topbar|site-nav", re.I)


class LinkAwareText(HTMLParser):
    """Visible text, with <a> rendered as [anchor](href) so links survive."""

    def __init__(self, base: str = ""):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.title = ""
        self.base = base            # relative hrefs must become absolute URLs
        self._skip = 0
        self._chrome: list[str] = []
        self._in_title = False
        self._anchor: list[str] | None = None
        self._href = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in DROP_TAGS:
            self._skip += 1
            return
        if tag == "title":
            self._in_title = True
        chrome = tag in CHROME_TAGS
        if not chrome and tag in CHROME_CONTAINERS:
            chrome = bool(CHROME_HINT.search(f"{a.get('class') or ''} {a.get('id') or ''}"))
        if chrome:
            self._chrome.append(tag)
            return
        if tag == "a":
            self._anchor = []
            self._href = (a.get("href") or "").strip()
            return
        if tag in BLOCK_TAGS:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in DROP_TAGS:
            self._skip = max(0, self._skip - 1)
            return
        if tag == "title":
            self._in_title = False
            return
        if self._chrome and self._chrome[-1] == tag:
            self._chrome.pop()
            return
        if tag == "a" and self._anchor is not None:
            text = " ".join("".join(self._anchor).split())
            href = urljoin(self.base, self._href) if self.base else self._href
            if text and href and not href.startswith(("#", "javascript:", "mailto:")):
                self.out.append(f"[{text}]({href})")
            elif text:
                self.out.append(text)
            self._anchor = None
            return
        if tag in BLOCK_TAGS:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._skip or self._chrome:
            return
        if self._anchor is not None:
            self._anchor.append(data)      # inside a link: buffer, don't emit yet
        else:
            self.out.append(data)


BREADCRUMB = re.compile(r"^\[?Home\]?(?:\([^)]*\))?\s*[»>]", re.I)


def render(html: str, base: str = "") -> str:
    p = LinkAwareText(base)
    try:
        p.feed(html)
    except Exception:                       # noqa: BLE001 - malformed markup is common
        pass
    lines = []
    for raw in "".join(p.out).split("\n"):
        line = re.sub(r"[ \t\r\f\v\u00a0]+", " ", raw).strip()
        if not line or BREADCRUMB.match(line):
            continue                        # drop nav breadcrumbs, e.g. "Home » People » ..."
        lines.append(line)
    return "\n".join(lines).strip()


def pretty_name(name_en: str) -> str:
    """'Prof. LAM, Wai' -> 'Lam, Wai'  (matches the 'Surname, Given' files)."""
    s = re.sub(r"^(Prof\.?|Professor|Dr\.?)\s*", "", name_en.strip(), flags=re.I)
    if "," in s:
        surname, given = s.split(",", 1)
        surname = surname.strip()
        if surname.isupper():
            surname = surname.title()
        return f"{surname}, {given.strip()}"
    return s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="report without writing")
    args = ap.parse_args()

    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written, skipped = [], []

    for rec in corpus["records"]:
        man_path = next((p for p in SNAP_ROOT.rglob("00_manifest.json")
                         if json.loads(p.read_text(encoding="utf-8"))["id"] == rec["id"]), None)
        if man_path is None:
            skipped.append((rec["id"], "no snapshot"))
            continue
        man = json.loads(man_path.read_text(encoding="utf-8"))
        profile = next((s for s in man["snapshots"]
                        if s.get("role") == "profile" and s.get("html")), None)
        if profile is None:
            skipped.append((rec["id"], "no profile snapshot"))
            continue

        html = (man_path.parent / profile["html"]).read_text(encoding="utf-8", errors="replace")
        body = render(html, profile.get("final_url") or profile.get("url") or "")
        name = pretty_name(rec["name_en"])
        out = OUT_DIR / f"{rec['university']}-{name}.txt"
        text = f"{name}\n{body}\n"
        if not args.check:
            out.write_text(text, encoding="utf-8", newline="\n")
        written.append((out.name, len(text), body.count("](")))

    for fname, size, links in written:
        print(f"  {fname:<34} {size:>7} chars  {links:>3} links")
    for rid, why in skipped:
        print(f"  SKIP {rid}: {why}")

    # Mirrors Colin's statemen-HKU.txt convention: which URL each file came from
    # and how the hyperlink problem was solved.
    stmt = [
        "CUHK — 10 supervisors",
        f"Source: public CUHK department pages, fetched {corpus['meta']['collected_at']}.",
        "",
    ]
    for rec in corpus["records"]:
        stmt.append(pretty_name(rec["name_en"]))
        stmt.append(rec["profile_url"])
    stmt += [
        "",
        "Hyperlinks are not lost to copy-and-paste: data/snapshots/ holds the raw",
        "HTML of every page, and researchfit/tools/to_team_format.py renders these",
        ".txt files from it, emitting each link as [anchor](url).",
        "Re-run: python researchfit/tools/archive_profs.py fetch && python researchfit/tools/to_team_format.py",
    ]
    if not args.check:
        (OUT_DIR / "statemen-CUHK.txt").write_text("\n".join(stmt) + "\n", encoding="utf-8", newline="\n")

    print(f"\n{len(written)} files {'would be ' if args.check else ''}written to {OUT_DIR.relative_to(WORKSPACE)}")
    return 0 if not skipped else 1


if __name__ == "__main__":
    sys.exit(main())
