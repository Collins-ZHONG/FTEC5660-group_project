"""Standalone, request-local discovery of official faculty links.

Run with ``python -m crawling.discover --input crawling/sample_input.json --mock crawling/mock_web.json``.
Only URLs are written to output; page text and student input stay in memory.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Protocol

SCHOOLS = {
    "HKU": ("hku.hk",),
    "CUHK": ("cuhk.edu.hk",),
    "HKUST": ("ust.hk", "hkust.edu.hk"),
    "POLYU": ("polyu.edu.hk",),
    "CITYU": ("cityu.edu.hk",),
    "HKBU": ("hkbu.edu.hk",),
    "UM": ("um.edu.mo",),
    "MUST": ("must.edu.mo",),
}
USER_AGENT = "ResearchFitDiscovery/0.1 (+public academic pages; contact local prototype maintainer)"
ROLE_RE = re.compile(r"\b(?:assistant |associate |full |research )?professor\b|\b(?:lecturer|academic staff|faculty member)\b", re.IGNORECASE)
RESEARCH_RE = re.compile(r"research (?:interests?|areas?|focus|topics?)|research direction|研究(?:方向|兴趣|领域)", re.IGNORECASE)
DIRECTORY_RE = re.compile(r"faculty|people|academic staff|our team|researchers|professors|师资|教职|人员", re.IGNORECASE)
GENERIC_HEADING_RE = re.compile(r"\b(?:faculty|directory|department|research|people|our team|academic staff)\b", re.IGNORECASE)
STOP = {"research", "study", "using", "with", "from", "into", "and", "the", "for", "how", "can", "data", "method", "methods", "faculty", "professor"}


def official_school(url: str) -> str | None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
        return None
    host = (parsed.hostname or "").lower().rstrip(".")
    for school, domains in SCHOOLS.items():
        if any(host == domain or host.endswith("." + domain) for domain in domains):
            return school
    return None


def clean_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
    query = [(key, value) for key, value in query if not key.lower().startswith(("utm_", "fbclid", "gclid"))]
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", urllib.parse.urlencode(query), ""))


def words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z][a-z0-9-]{2,}", text.lower()) if word not in STOP}


@dataclass(frozen=True)
class Intent:
    question: str
    detail: str
    alternate_terms: str
    method: str
    experience: str
    experience_search_terms: str
    exclusions: tuple[str, ...]
    explore: bool

    @classmethod
    def from_json(cls, data: dict) -> Intent:
        questions = data.get("questions", [])
        if not isinstance(questions, list) or len(questions) > 3:
            raise ValueError("questions must contain at most three items")
        index = data.get("question_index", 0)
        if not isinstance(index, int) or index < 0 or (questions and index >= len(questions)):
            raise ValueError("question_index is out of range")
        experiences = data.get("selected_experiences", [])
        explore = data.get("explore", False)
        if not isinstance(experiences, list) or len(experiences) > 2 or (explore and experiences):
            raise ValueError("select at most two experiences; explore mode selects none")
        if any(not isinstance(item, dict) or item.get("confirmed") is not True or not item.get("text", "").strip() for item in experiences):
            raise ValueError("selected experiences must be confirmed and nonempty")
        q = questions[index] if questions else {}
        if q and (not isinstance(q, dict) or not q.get("text", "").strip()):
            raise ValueError("the current research question is empty")
        if not q and not experiences:
            raise ValueError("provide a research question or confirmed experience")
        if not q and not str(data.get("experience_search_terms", "")).strip():
            raise ValueError("experience-only search requires user-reviewed experience_search_terms")
        exclusions = data.get("exclusions", [])
        if not isinstance(exclusions, list) or any(not isinstance(item, str) for item in exclusions):
            raise ValueError("exclusions must be a list of strings")
        return cls(
            question=q.get("text", "").strip(), detail=q.get("detail", "").strip(),
            alternate_terms=q.get("alternate_terms", "").strip(),
            method=str(data.get("method_preference", "")).strip(),
            experience=" ".join(item["text"].strip() for item in experiences),
            experience_search_terms=str(data.get("experience_search_terms", "")).strip(),
            exclusions=tuple(item.strip().lower() for item in exclusions if item.strip()),
            explore=explore,
        )

    def query(self, school: str, phase: str) -> str:
        domain = SCHOOLS[school][0]
        core = self.question or self.experience_search_terms
        if phase == "initial_a":
            terms = core
        elif phase == "initial_b":
            terms = " ".join(part for part in (self.alternate_terms, self.detail, self.method) if part) or core
        elif phase == "expand_1":
            terms = " ".join(part for part in (self.alternate_terms or core, "faculty research interests") if part)
        elif phase == "expand_2":
            terms = " ".join(part for part in (core, "department faculty laboratory") if part)
        else:
            terms = " ".join(part for part in (core, self.method or self.detail, "research group") if part)
        terms = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", " ", terms)
        terms = re.sub(r"(?<!\w)(?:\+?\d[\d() .-]{7,}\d)(?!\w)", " ", terms)
        return f"site:{domain} {' '.join(terms.split())[:300]} professor"

    def relevance(self, research_text: str) -> int:
        target = words(f"{self.question} {self.detail} {self.alternate_terms} {self.method}")
        if not target:
            target = words(self.experience)
        score = len(target & words(research_text)) * 3
        if not self.explore:
            score += len(words(self.experience) & words(research_text))
        return score


class SearchProvider(Protocol):
    def search(self, school: str, query: str, phase: str) -> list[str]: ...


class PageProvider(Protocol):
    def get(self, url: str) -> str: ...


class MatchScorer(Protocol):
    """External matching stage; deliberately separate from search relevance."""

    def score(self, candidate: Candidate, intent: Intent) -> float: ...


class MockProvider:
    def __init__(self, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.results = data["search"]
        self.pages = data["pages"]

    def search(self, school: str, query: str, phase: str) -> list[str]:
        return list(self.results.get(f"{school}:{phase}", []))

    def get(self, url: str) -> str:
        return self.pages[clean_url(url)]


class MockScorer:
    """Synthetic matching scores used only by the offline prototype."""

    def __init__(self, path: Path):
        self.scores = json.loads(path.read_text(encoding="utf-8")).get("match_scores", {})
        self.calls: Counter = Counter()

    def score(self, candidate: Candidate, intent: Intent) -> float:
        key = (candidate.school, candidate.name)
        self.calls[key] += 1
        try:
            return float(self.scores[candidate.name])
        except KeyError as exc:
            raise ValueError(f"no synthetic match score for {candidate.name}") from exc


class _OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if official_school(newurl) != official_school(req.full_url):
            raise ValueError("redirect left the official school domain")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class LiveProvider:
    """Bing RSS discovery plus robots-aware, bounded official HTML reads."""

    def __init__(self, timeout: float = 8, max_bytes: int = 500_000, min_delay: float = 1):
        self.timeout, self.max_bytes, self.min_delay = timeout, max_bytes, min_delay
        self._opener = urllib.request.build_opener(_OfficialRedirect())
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._last_request: dict[str, float] = {}

    def search(self, school: str, query: str, phase: str) -> list[str]:
        endpoint = "https://www.bing.com/search?format=rss&q=" + urllib.parse.quote(query)
        request = urllib.request.Request(endpoint, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = response.read(self.max_bytes + 1)
        if len(data) > self.max_bytes:
            raise ValueError("search response too large")
        root = ET.fromstring(data)
        return [link.text.strip() for link in root.findall("./channel/item/link") if link.text and official_school(link.text.strip()) == school]

    def get(self, url: str) -> str:
        school = official_school(url)
        if not school:
            raise ValueError("not an official HTTPS school URL")
        parts = urllib.parse.urlsplit(url)
        origin = f"https://{parts.hostname}"
        # A fresh opener handles redirects, but urllib also honors proxy settings.
        # Keep the prototype on public DNS names; private IP redirects are rejected
        # by the school-domain check above.
        if origin not in self._robots:
            robots_url = origin + "/robots.txt"
            try:
                with self._opener.open(urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT}), timeout=self.timeout) as response:
                    robots_bytes = response.read(100_001)
                if len(robots_bytes) > 100_000:
                    raise ValueError("robots rules too large")
                parser = urllib.robotparser.RobotFileParser()
                parser.parse(robots_bytes.decode("utf-8", "replace").splitlines())
            except (OSError, ValueError, urllib.error.URLError) as exc:
                raise ValueError("robots rules unavailable") from exc
            self._robots[origin] = parser
        if not self._robots[origin].can_fetch(USER_AGENT, url):
            raise ValueError("robots disallows page")
        delay = self.min_delay - (time.monotonic() - self._last_request.get(origin, 0))
        if delay > 0:
            time.sleep(delay)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        self._last_request[origin] = time.monotonic()
        with self._opener.open(request, timeout=self.timeout) as response:
            if official_school(response.url) != school:
                raise ValueError("redirect left the official school domain")
            if "text/html" not in response.headers.get("Content-Type", ""):
                raise ValueError("page is not HTML")
            data = response.read(self.max_bytes + 1)
            charset = response.headers.get_content_charset() or "utf-8"
        if len(data) > self.max_bytes:
            raise ValueError("page too large")
        return data.decode(charset, "replace")


class FacultyHTML(HTMLParser):
    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.heading = ""
        self.role_text: list[str] = []
        self.research_text: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._stack: list[tuple[str, list[str], str | None]] = []
        self._in_research = False
        self._skip = 0

    def handle_starttag(self, tag: str, attrs):
        if tag in ("script", "style", "nav", "footer"):
            self._skip += 1
        if self._skip:
            return
        if tag in ("h1", "h2", "h3", "p", "li", "a"):
            self._stack.append((tag, [], dict(attrs).get("href") if tag == "a" else None))

    def handle_data(self, data: str):
        if not self._skip:
            for _, buffer, _ in self._stack:
                buffer.append(data)

    def handle_endtag(self, tag: str):
        if tag in ("script", "style", "nav", "footer") and self._skip:
            self._skip -= 1
            return
        if self._skip or not self._stack or tag != self._stack[-1][0]:
            return
        _, buffer, href = self._stack.pop()
        text = " ".join(" ".join(buffer).split())
        if tag == "h1" and text and not self.heading:
            self.heading = text
        if tag in ("h1", "h2", "h3"):
            self._in_research = bool(RESEARCH_RE.search(text))
        elif tag in ("p", "li") and text:
            self.role_text.append(text)
            if self._in_research:
                self.research_text.append(text)
        elif tag == "a" and href and text:
            self.links.append((urllib.parse.urljoin(self.base, href), text))


@dataclass
class Candidate:
    school: str
    name: str
    profile_url: str
    evidence_url: str
    relevance_score: int
    match_score: float | None = None


@dataclass
class Report:
    queries: Counter = field(default_factory=Counter)
    pages: Counter = field(default_factory=Counter)
    rejected: Counter = field(default_factory=Counter)
    candidates: list[Candidate] = field(default_factory=list)
    evaluated: list[Candidate] = field(default_factory=list)
    score_errors: Counter = field(default_factory=Counter)
    stop_reason: str = ""
    completed_first_pass: set[str] = field(default_factory=set)


def inspect_page(url: str, html: str, intent: Intent) -> tuple[Candidate | None, list[str], str]:
    school = official_school(url)
    if not school:
        return None, [], "outside_scope"
    page = FacultyHTML(url)
    page.feed(html)
    directory_links = [clean_url(link) for link, label in page.links if official_school(link) == school and DIRECTORY_RE.search(label + " " + link)]
    directory_links = list(dict.fromkeys(directory_links))[:20]
    name = page.heading.strip()
    if not name or len(name) > 100 or GENERIC_HEADING_RE.search(name) or not ROLE_RE.search(" ".join(page.role_text[:5])):
        return None, directory_links, "identity_unverified"
    research = " ".join(page.research_text)
    if not research:
        return None, directory_links, "research_section_missing"
    if any(exclusion in research.lower() for exclusion in intent.exclusions):
        return None, directory_links, "excluded_topic"
    score = intent.relevance(research)
    if score == 0:
        return None, directory_links, "no_research_overlap"
    return Candidate(school, name, clean_url(url), clean_url(url), score), directory_links, "accepted"


def discover(intent: Intent, search: SearchProvider, pages: PageProvider, scorer: MatchScorer, *,
             target_candidates: int = 9, threshold: float = 75, max_queries: int = 64,
             max_pages: int = 160, max_seconds: float = 180) -> Report:
    if target_candidates <= 0 or not 0 <= threshold <= 100:
        raise ValueError("target_candidates must be positive and threshold must be 0..100")
    report = Report()
    start = time.monotonic()
    seen_urls: set[str] = set()
    seen_people: set[tuple[str, str]] = set()
    evaluated_people: set[tuple[str, str]] = set()
    no_new_rounds = 0
    phases = (("initial_a", "initial_b"), ("expand_1",), ("expand_2",), ("expand_3",))

    def score_pending() -> None:
        # Score each verified identity once, even when a crawl budget interrupts
        # the current batch. Search relevance never substitutes for this score.
        for candidate in report.evaluated:
            key = (candidate.school, re.sub(r"\W+", "", candidate.name).casefold())
            if key in evaluated_people:
                continue
            evaluated_people.add(key)
            try:
                score = float(scorer.score(candidate, intent))
                if not math.isfinite(score) or not 0 <= score <= 100:
                    raise ValueError("match score must be finite and between 0 and 100")
                candidate.match_score = score
            except (OSError, ValueError, KeyError, TypeError):
                report.score_errors["scorer_error"] += 1
                continue
            if candidate.match_score > threshold:
                report.candidates.append(candidate)

    for phase_group in phases:
        added = 0
        jobs: list[tuple[str, str, str]] = []
        budget_limited = False
        for phase in phase_group:
            for school in SCHOOLS:
                if sum(report.queries.values()) + len(jobs) >= max_queries or time.monotonic() - start >= max_seconds:
                    budget_limited = True
                    break
                jobs.append((school, intent.query(school, phase), phase))
            if budget_limited:
                break

        def run_search(job: tuple[str, str, str]) -> list[str] | None:
            school, query, phase = job
            try:
                return search.search(school, query, phase)
            except (OSError, ValueError, ET.ParseError):
                return None

        with ThreadPoolExecutor(max_workers=4) as executor:
            found_batches = list(executor.map(run_search, jobs))
        for (school, _query, phase), found in zip(jobs, found_batches, strict=True):
            report.queries[school] += 1
            if found is None:
                report.rejected["search_error"] += 1
                continue
            if phase in ("initial_a", "initial_b"):
                report.completed_first_pass.add(f"{school}:{phase}")
            queue = deque((clean_url(url), 0) for url in found if official_school(url) == school)
            while queue:
                if sum(report.pages.values()) >= max_pages or time.monotonic() - start >= max_seconds:
                    score_pending()
                    report.stop_reason = "budget_exhausted_incomplete"
                    return report
                url, depth = queue.popleft()
                if url in seen_urls or official_school(url) != school:
                    continue
                seen_urls.add(url)
                report.pages[school] += 1
                try:
                    html = pages.get(url)
                    candidate, links, status = inspect_page(url, html, intent)
                except (OSError, KeyError, ValueError, urllib.error.URLError, UnicodeError):
                    report.rejected["page_unavailable"] += 1
                    continue
                if status != "accepted":
                    report.rejected[status] += 1
                if candidate:
                    key = (school, re.sub(r"\W+", "", candidate.name).casefold())
                    if key not in seen_people:
                        seen_people.add(key)
                        report.evaluated.append(candidate)
                        added += 1
                if depth == 0 and status == "identity_unverified":
                    queue.extend((link, 1) for link in links if link not in seen_urls)
        # The matching scorer is called once per verified person.
        score_pending()

        if len(report.candidates) >= target_candidates:
            report.stop_reason = "target_candidates_reached"
            break
        if phase_group[0].startswith("expand_"):
            no_new_rounds = 0 if added else no_new_rounds + 1
            if no_new_rounds >= 2:
                break
        if budget_limited:
            report.stop_reason = "budget_exhausted_incomplete"
            break
    if not report.stop_reason:
        if report.score_errors["scorer_error"]:
            report.stop_reason = "incomplete_scoring_errors"
        elif len(report.completed_first_pass) < 2 * len(SCHOOLS) or report.rejected["search_error"]:
            report.stop_reason = "incomplete_search_errors"
        elif no_new_rounds >= 2:
            report.stop_reason = "two_expansions_without_new_people"
        else:
            report.stop_reason = "planned_query_variants_exhausted"
    report.candidates.sort(key=lambda c: (-float(c.match_score or 0), c.school, c.name.casefold(), c.profile_url))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover official HK/Macau faculty links for one synthetic or consented student intent")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--mock", type=Path, help="Use offline search and HTML fixtures")
    parser.add_argument("--live", action="store_true", help="Use public search and official websites")
    parser.add_argument("--output", type=Path, help="TXT destination; mock defaults to sample_professor_links.txt")
    parser.add_argument("--max-queries", type=int, default=64)
    parser.add_argument("--max-pages", type=int, default=160)
    parser.add_argument("--max-seconds", type=float, default=180)
    args = parser.parse_args()
    if args.mock is None and not args.live or args.mock is not None and args.live:
        parser.error("choose exactly one of --mock or --live")
    if min(args.max_queries, args.max_pages, args.max_seconds) <= 0:
        parser.error("budgets must be positive")
    input_data = json.loads(args.input.read_text(encoding="utf-8"))
    if args.live and input_data.get("external_search_consent") is not True:
        parser.error("live search requires external_search_consent=true in the input")
    intent = Intent.from_json(input_data)
    if args.live:
        parser.error("live threshold screening needs an explicitly configured MatchScorer; no real matching API is wired into this standalone prototype")
    provider = MockProvider(args.mock)
    scorer = MockScorer(args.mock)
    report = discover(intent, provider, provider, scorer, max_queries=args.max_queries,
                      max_pages=args.max_pages, max_seconds=args.max_seconds)
    output = args.output or Path(__file__).parent / "output" / ("sample_professor_links.txt" if args.mock else "professor_links.txt")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(f"{item.profile_url}\t{item.evidence_url}\n" for item in report.candidates), encoding="utf-8")
    print(f"stop={report.stop_reason} qualified={len(report.candidates)} evaluated={len(report.evaluated)} threshold=>75 queries={sum(report.queries.values())} pages={sum(report.pages.values())}")
    for school in SCHOOLS:
        print(f"{school}: queries={report.queries[school]} pages={report.pages[school]} verified={sum(c.school == school for c in report.candidates)}")
    print("rejected=" + json.dumps(dict(report.rejected), sort_keys=True))
    print("scoring_errors=" + json.dumps(dict(report.score_errors), sort_keys=True))


if __name__ == "__main__":
    main()
