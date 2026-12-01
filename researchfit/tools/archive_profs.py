#!/usr/bin/env python3
"""Archive public supervisor pages into .cache/snapshots/ as verifiable snapshots.

Design rule: ONE URL = ONE SNAPSHOT = ONE FILE SET. A quote is only trustworthy
if you can point at exactly which URL it came from, so we never merge two pages
into one text blob.

Usage:
    python archive_profs.py fetch            # archive all records
    python archive_profs.py fetch --only cuhk-seem-lam-wai
    python archive_profs.py verify           # check every quote substring-matches
                                             # its stored snapshot

Stdlib only: urllib + html.parser. No requests, no bs4, no Playwright.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

# ---------------------------------------------------------------- paths

SCRIPT = Path(__file__).resolve()
WORKSPACE = SCRIPT.parents[2]              # repo root
CORPUS = WORKSPACE / "researchfit" / "data" / "supervisors_cuhk.json"
OUT_ROOT = WORKSPACE / ".cache" / "snapshots"   # local, gitignored; rebuildable evidence layer
TEAM_DIR = WORKSPACE / "data" / "profs_original"  # the committed artifact: one .txt per professor

UA = "ResearchFit-CorpusBuilder/0.1 (course project; polite crawl, 1 req/1.5s)"
DELAY = 1.5          # seconds between requests, per host
TIMEOUT = 30
MAX_FOLLOW = 3       # extra pages beyond the profile page

DEPT_CODE = {
    "SEEM": "SEEM",
    "Statistics and Data Science": "STA",
    "CSE": "CSE",
}

# ---------------------------------------------------------------- policy

# A link is only followed if it is clearly a *personal* or *documented* page,
# never a department nav link. Nav links (people/academic-staff/programmes)
# repeat on every page and would just re-archive the same menus.
FOLLOW_RULES = [
    # URL-only patterns: a CUHK personal page ends at the ~user segment, so a
    # subpath (/~textmine/dataset/...) is a sub-page, not the person's homepage.
    # These must be matched against the URL alone — an end anchor would other-
    # wise also have to hold at the end of the anchor text, and never matches.
    (re.compile(r"~[A-Za-z0-9_.-]+/?$"), "homepage"),
    (re.compile(r"sites\.google\.com"), "homepage"),
]
# Patterns matched against URL *and* anchor text (a link labelled
# "Publications" or "Job Vacancies" is worth following wherever it lives).
TEXT_RULES = [
    (re.compile(r"publication|/pub", re.I), "publications"),
    (re.compile(r"vacanc|opening|recruit|join", re.I), "recruitment"),
]

# Never fetched, only recorded as an edge in links.json.
NEVER_FETCH = re.compile(
    r"^(mailto:|javascript:|tel:|#)|"
    r"\.(pdf|docx?|pptx?|xlsx?|zip|gz|jpg|jpeg|png|gif|svg|mp4)$|"
    r"scholar\.google|researchgate\.net|linkedin\.com|twitter\.com|x\.com|"
    r"facebook\.com|youtube\.com|doi\.org|orcid\.org",
    re.I,
)

# Tags whose text is never page content.
DROP_TAGS = {"script", "style", "noscript", "template", "svg"}

# Elements that are chrome, not content — used for the *.main.txt variant.
CHROME_TAGS = {"nav", "header", "footer", "aside"}
CHROME_CONTAINERS = {"div", "ul", "ol", "section", "table", "span"}
CHROME_HINT = re.compile(r"menu|sidebar|breadcrumb|footer|masthead|topbar|site-nav", re.I)


def allowed_host(host: str) -> bool:
    return host.endswith("cuhk.edu.hk") or host in {"sites.google.com"}


def name_tokens(name_en: str) -> list[str]:
    """Name fragments used to decide whether a personal URL belongs to this person.

    A colleague sidebar is full of other people's ~homepages, so following any
    /~xxx/ link silently archives the wrong professor under the wrong folder.
    """
    s = re.sub(r"^(Prof\.?|Professor|Dr\.?)\s*", "", name_en.strip(), flags=re.I)
    parts = [p.lower() for p in re.split(r"[\s,]+", s) if p]
    return [p for p in parts if len(p) >= 3]


def owned_by(url: str, tokens: list[str]) -> bool:
    blob = urllib.parse.unquote(url).lower()
    return any(t in blob for t in tokens)


def url_key(url: str) -> str:
    """Scheme-insensitive identity, so http://x/ and https://x/ collapse to one page."""
    p = urllib.parse.urlsplit(url)
    host = p.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host + p.path.rstrip("/") + ("?" + p.query if p.query else "")


# ---------------------------------------------------------------- fetching

def http_get(url: str, timeout: int = TIMEOUT, attempts: int = 3):
    """Return (status, final_url, raw_bytes, headers). Never raises on HTTP errors.

    Transient connection resets happen against these university hosts (one record
    returned status 0 mid-run), so connection-level failures and 5xx are retried
    with backoff. 4xx is a real answer and is not retried.
    """
    result = (0, url, b"", {})
    for i in range(attempts):
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "en,zh-HK;q=0.8",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.geturl(), r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            result = (e.code, url, b"", dict(e.headers or {}))
            if e.code < 500:
                return result
        except Exception as e:                          # noqa: BLE001 - network layer
            result = (0, url, b"", {"error": f"{type(e).__name__}: {e}"})
        if i < attempts - 1:
            time.sleep(2.0 * (i + 1))
    return result


_ROBOTS_CACHE: dict[str, list[str]] = {}


def robots_disallows(url: str) -> bool:
    """Minimal robots.txt check for the wildcard user-agent."""
    parts = urllib.parse.urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _ROBOTS_CACHE:
        rules: list[str] = []
        status, _, body, _ = http_get(base + "/robots.txt", timeout=15)
        if status == 200:
            applies = False
            for line in body.decode("utf-8", "replace").splitlines():
                line = line.split("#", 1)[0].strip()
                if not line or ":" not in line:
                    continue
                k, v = line.split(":", 1)
                k, v = k.strip().lower(), v.strip()
                if k == "user-agent":
                    applies = v == "*" or "researchfit" in v.lower()
                elif k == "disallow" and applies and v:
                    rules.append(v)
        _ROBOTS_CACHE[base] = rules
    path = parts.path or "/"
    return any(path.startswith(r.rstrip("*")) for r in _ROBOTS_CACHE[base])


# ---------------------------------------------------------------- html -> text

class TextExtractor(HTMLParser):
    """Collects visible text, and separately the text outside chrome elements."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.all_parts: list[str] = []
        self.main_parts: list[str] = []
        self.links: list[tuple[str, str, bool]] = []   # (href, anchor_text, inside_chrome)
        self.title = ""
        self._chrome_stack: list[str] = []
        self._in_title = False
        self._skip_depth = 0
        self._anchor: list[str] | None = None
        self._anchor_href = ""
        self._anchor_chrome = False

    # -- tag handling
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        if tag in DROP_TAGS:
            self._skip_depth += 1
        if tag == "a":
            self._anchor = []
            self._anchor_href = a.get("href", "") or ""
            self._anchor_chrome = bool(self._chrome_stack)
        chrome = tag in CHROME_TAGS
        if not chrome and tag in CHROME_CONTAINERS:
            hint = f"{a.get('class') or ''} {a.get('id') or ''}"
            chrome = bool(CHROME_HINT.search(hint))
        if chrome:
            self._chrome_stack.append(tag)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in DROP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        if tag == "a" and self._anchor is not None:
            text = " ".join("".join(self._anchor).split())
            if self._anchor_href:
                self.links.append((self._anchor_href, text, self._anchor_chrome))
            self._anchor = None
        # pop only when it matches the top of the stack, so a stray </div>
        # cannot unbalance the page and silently blank the main text
        if self._chrome_stack and self._chrome_stack[-1] == tag:
            self._chrome_stack.pop()

    # -- text
    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._skip_depth:
            return
        self.all_parts.append(data)
        if not self._chrome_stack:
            self.main_parts.append(data)
        if self._anchor is not None:
            self._anchor.append(data)


def normalise(parts: list[str]) -> str:
    text = "\n".join(parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    # CUHK pages use a lone "_" as an italic placeholder, which splits words:
    # "Machine\n_\nLearning" -> "Machine Learning". Without this, a perfectly
    # good quote fails substring verification.
    text = re.sub(r"\s+_\s+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    lines = [ln.strip() for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def decode(raw: bytes, headers: dict) -> str:
    ctype = headers.get("Content-Type", "") or ""
    m = re.search(r"charset=([\w-]+)", ctype, re.I)
    encodings = [m.group(1)] if m else []
    m2 = re.search(rb'charset=["\']?([\w-]+)', raw[:4000], re.I)
    if m2:
        encodings.append(m2.group(1).decode("ascii", "ignore"))
    for enc in encodings + ["utf-8", "big5", "gb18030", "latin-1"]:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


# ---------------------------------------------------------------- archiving

def classify(href: str, anchor: str) -> str:
    for pattern, kind in FOLLOW_RULES:
        if pattern.search(href):
            return kind
    blob = f"{href} {anchor}"
    for pattern, kind in TEXT_RULES:
        if pattern.search(blob):
            return kind
    host = urllib.parse.urlsplit(href).netloc
    if allowed_host(host):
        return "cuhk_other"
    return "external"


def should_follow(url: str, kind: str) -> bool:
    if kind not in {"homepage", "publications", "recruitment"}:
        return False
    if NEVER_FETCH.search(url):
        return False
    return allowed_host(urllib.parse.urlsplit(url).netloc)


def slug_from_id(rec_id: str) -> tuple[str, str]:
    """cuhk-seem-lam-wai -> ('SEEM', 'lam-wai')"""
    parts = rec_id.split("-")
    return parts[1].upper(), "-".join(parts[2:])


def archive_record(rec: dict, dry: bool = False) -> dict:
    dept_code, slug = slug_from_id(rec["id"])
    folder = OUT_ROOT / rec["university"] / DEPT_CODE.get(rec["department"], dept_code) / slug
    tokens = name_tokens(rec["name_en"])

    targets: list[tuple[str, str]] = [("profile", rec["profile_url"])]
    if rec.get("lab_url"):
        targets.append(("lab", rec["lab_url"]))
    # Every URL the corpus cites needs a local snapshot, otherwise its quote
    # cannot be verified offline and the evidence link is decorative.
    for s in rec.get("sources", []):
        u = s.get("url")
        if u and not any(url_key(u) == url_key(t[1]) for t in targets):
            targets.append(("cited", u))
    targets = targets[:6]

    manifest = {
        "id": rec["id"],
        "name_en": rec["name_en"],
        "name_zh": rec.get("name_zh"),
        "university": rec["university"],
        "department": rec["department"],
        "bucket": rec["bucket"],
        "folder": str(folder.relative_to(WORKSPACE)).replace("\\", "/"),
        "built_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "policy": {
            "follow_depth": 1,
            "max_extra_pages": MAX_FOLLOW,
            "follow_rules": "personal homepage (~ or sites.google.com), publications, recruitment/vacancies",
            "never_fetch": "pdf/doc/zip, scholar.google, researchgate, linkedin, doi.org, mailto",
            "note": "One URL = one snapshot. Quotes must substring-match main_text.",
        },
        "snapshots": [],
        "link_index": [],
    }

    seen: set[str] = set()
    queued: set[str] = {url_key(u) for _, u in targets}
    followed = 0
    idx = 0
    while targets:
        role, url = targets.pop(0)
        k = url_key(url)
        if k in seen:
            continue
        seen.add(k)
        if robots_disallows(url):
            manifest["snapshots"].append({"n": None, "role": role, "url": url,
                                          "status": "skipped_robots"})
            print(f"    [--] robots  {role:<12} {url}")
            continue
        idx += 1
        status, final_url, raw, headers = http_get(url)
        snap = {"n": idx, "role": role, "url": url, "final_url": final_url,
                "status": status, "bytes": len(raw), "fetched_at":
                datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")}
        if status != 200 or not raw:
            snap["error"] = headers.get("error", "non-200 or empty body")
            manifest["snapshots"].append(snap)
            print(f"    [{idx}] {status:>3} {role:<12} {url}")
            time.sleep(DELAY)
            continue

        html = decode(raw, headers)
        parser = TextExtractor()
        try:
            parser.feed(html)
        except Exception as e:                  # noqa: BLE001
            snap["parse_warning"] = f"{type(e).__name__}: {e}"

        stem = f"{idx:02d}_{role}"
        (folder).mkdir(parents=True, exist_ok=True)
        full_text = normalise(parser.all_parts)
        main_text = normalise(parser.main_parts)
        degraded = len(main_text) < 500 and len(full_text) > 3000
        if degraded:
            main_text = full_text       # never ship a blank "content" file
        (folder / f"{stem}.html").write_bytes(raw)
        (folder / f"{stem}.txt").write_text(full_text, encoding="utf-8")
        (folder / f"{stem}.main.txt").write_text(main_text, encoding="utf-8")

        snap.update({
            "title": " ".join(parser.title.split()),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "html": f"{stem}.html",
            "text": f"{stem}.txt",
            "main_text": f"{stem}.main.txt",
            "chars_full": len(full_text),
            "chars_main": len(main_text),
            "chrome_strip": "fallback_full" if degraded else "ok",
            "links_found": len(parser.links),
        })
        manifest["snapshots"].append(snap)
        print(f"    [{idx}] {status:>3} {role:<12} {snap['chars_main']:>6} chars  {url}")

        # -- record every link as an edge; follow only whitelisted, non-nav ones
        for href, anchor, in_chrome in parser.links:
            absolute = urllib.parse.urljoin(final_url, href)
            scheme = urllib.parse.urlsplit(absolute).scheme
            if scheme not in {"http", "https", "mailto"}:
                continue
            kind = classify(absolute, anchor)
            entry = {"from": url, "anchor": anchor[:120], "href": absolute,
                     "kind": kind, "inside_chrome": in_chrome, "followed": False}
            manifest["link_index"].append(entry)

            k = url_key(absolute)
            owned = kind != "homepage" or owned_by(absolute, tokens)
            if (not in_chrome and owned
                    and should_follow(absolute, kind)
                    and k not in seen
                    and k not in queued
                    and followed < MAX_FOLLOW):
                queued.add(k)
                followed += 1
                targets.append((kind, absolute))
                entry["followed"] = True

        time.sleep(DELAY)

    # de-duplicate the link index: the same nav link recurs on every snapshot
    merged: dict[tuple[str, str], dict] = {}
    for e in manifest["link_index"]:
        key = (e["href"], e["kind"])
        if key in merged:
            merged[key]["followed"] |= e["followed"]
        else:
            merged[key] = e
    manifest["link_index"] = list(merged.values())

    if not dry:
        (folder).mkdir(parents=True, exist_ok=True)
        (folder / "00_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


# ---------------------------------------------------------------- verify

FOLD = str.maketrans({
    "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u00a0": " ",
})


def fold(s: str) -> str:
    """Comparison form: typographic punctuation folded, whitespace squashed."""
    return re.sub(r"\s+", " ", s.translate(FOLD)).strip()


def verify() -> int:
    """Every quote must substring-match the snapshot of the URL it is attributed to.

    Matching against *any* file in the folder would be too lenient: a quote from
    a lab page could silently "verify" against the profile page and the evidence
    trail would be wrong even though the string exists somewhere.
    """
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    ok = bad = wrong_src = unarchived = missing = 0

    for rec in corpus["records"]:
        dept_code, slug = slug_from_id(rec["id"])
        folder = OUT_ROOT / rec["university"] / DEPT_CODE.get(rec["department"], dept_code) / slug
        man_path = folder / "00_manifest.json"
        if not man_path.exists():
            print(f"  MISSING     {rec['id']}  (no snapshot folder)")
            missing += 1
            continue
        man = json.loads(man_path.read_text(encoding="utf-8"))

        texts: dict[str, str] = {}
        for snap in man["snapshots"]:
            if snap.get("main_text"):
                f = folder / snap["main_text"]
                if f.exists():
                    texts[url_key(snap["url"])] = fold(f.read_text(encoding="utf-8"))

        for src in rec["sources"]:
            q = src.get("quote")
            if not q:
                continue
            needle = fold(q)
            k = url_key(src["url"])
            if k not in texts:
                print(f"  UNARCHIVED  {rec['id']:<26} {src['url']}")
                unarchived += 1
            elif needle in texts[k]:
                ok += 1
            else:
                elsewhere = next((u for u, t in texts.items() if needle in t), None)
                if elsewhere:
                    print(f"  WRONG SRC   {rec['id']:<26} quote is from {elsewhere}, not {k}")
                    wrong_src += 1
                else:
                    print(f"  FAIL        {rec['id']:<26} {needle[:64]}")
                    bad += 1

    print(f"\nquotes: {ok} verified, {bad} not found, {wrong_src} wrong source, "
          f"{unarchived} unarchived, {missing} records without snapshot")
    return 0 if (bad or wrong_src or missing) == 0 else 1


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["fetch", "verify"])
    ap.add_argument("--only", default=None, help="archive a single record id")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.command == "verify":
        return verify()

    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    recs = [r for r in corpus["records"] if not args.only or r["id"] == args.only]
    if not recs:
        print(f"no record matched {args.only!r}")
        return 1

    print(f"archiving {len(recs)} records -> {OUT_ROOT}")
    for rec in recs:
        print(f"\n> {rec['id']}  ({rec['name_en']})")
        archive_record(rec, dry=args.dry_run)
    print("\ndone")
    return 0


if __name__ == "__main__":
    sys.exit(main())
