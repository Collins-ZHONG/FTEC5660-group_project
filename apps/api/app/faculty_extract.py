"""A02/A03/A04: research chunk extraction, normalization, recruitment state, coverage report.

The three source shapes (HKU/CUHK page copies, HKUST factual excerpts) each use a different layout:
  * bullet items        `* Graph Mining and Query Processing`
  * consecutive links   `[Causal Inference](url)[Network Modelling](url)`
  * comma sentence      `Actuarial science, capital allocation, ...`
  * excerpt marker      `[S1] Machine learning; Deep learning`
Split priority: bullet -> newline -> semicolon -> comma (only when it is clearly a list).

A03 constraints: at most 6 chunks per professor; source sentences are never truncated; fewer than 2
chunks is recorded as sparse; an extraction that yields nothing is marked needs_review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .schemas import (
    ExtractionDepth,
    ProfessorRecord,
    RecruitmentState,
    RecruitmentStatus,
    ResearchChunk,
    ReviewStatus,
    RightsStatus,
)
from .source_reader import RawSource, slug, supervisor_id

CHECKED_AT = "2026-12-01"
MAX_CHUNKS = 6

LINK_RE = re.compile(r"\[([^\]\[]+)\]\(([^)\s]+)\)")
URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
HEADER_RE = re.compile(r"^\s*(?:\d+\.\s*)?research\s+interests?\b.*$", re.I | re.M)
BULLET_RE = re.compile(r"^\s*(?:[*-]|•|\[S\d+\])\s+")
STOP_RE = re.compile(
    r"^\s*(?:\d+\.\s*)?(?:selected\b|publications?\b|teaching\b|awards?\b|academic\b|professional\b|"
    r"education\b|contact\b|profile\b|biography\b|recruitment\b|verification\b|"
    r"office\b|tel\b|e-?mail\b|position\b|institution\b|sources?\b)",
    re.I,
)
DEPT_RE = re.compile(r"Department\s+(?:of\s+([A-Z][^\n]{3,70})|:\s*([^\n]{3,80}))")

# --- A04 recruitment: check "could not verify" first, then closed, then open ---------------
REC_UNVERIFIED_RE = re.compile(
    r"no\s+explicit[, ]+current\s+opening\s+or\s+closure\s+was\s+verified", re.I)
REC_CLOSED_RE = re.compile(
    r"\bpaus(?:e|es|ed|ing)\s+(?:new\s+)?(?:students?|admissions?|visitors?)\b|"
    r"\bnot\s+(?:currently\s+)?(?:accepting|recruiting|taking)\b|"
    r"\bno\s+(?:current\s+)?openings?\b", re.I)
REC_OPEN_RE = re.compile(
    r"\bgraduate\s+student\s+recruitment\b|"
    r"\bopenings?\s+for\s+(?:postdocs?|ph\.?\s?d|students?|research\s+assistants?)\b|"
    r"\b(?:is|are)\s+recruiting\b|\baccepting\s+(?:new\s+)?students?\b|"
    r"\blooking\s+for\s+(?:highly\s+motivated\s+)?(?:ph\.?\s?d|students?)\b", re.I)


@dataclass
class ExtractionIssue:
    supervisor_id: str
    code: str
    detail: str = ""


@dataclass
class CoverageReport:
    files_total: int = 0
    files_parsed: int = 0
    statements_skipped: int = 0
    chunks_total: int = 0
    chunks_per_file: dict[str, int] = field(default_factory=dict)
    sparse: list[str] = field(default_factory=list)
    needs_review: list[str] = field(default_factory=list)
    recruitment: dict[str, int] = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "files_total": self.files_total,
            "files_parsed": self.files_parsed,
            "statements_skipped": self.statements_skipped,
            "chunks_total": self.chunks_total,
            "chunks_per_file": self.chunks_per_file,
            "sparse": self.sparse,
            "needs_review": self.needs_review,
            "recruitment": self.recruitment,
            "issues": self.issues,
        }


# --------------------------------------------------------------------- text cleaning

def _clean_pieces(pieces: list[tuple[int, str]]) -> tuple[str, list[int]]:
    """Clean one block of text (possibly several physical lines joined) and keep an offset map.

    Each item of `pieces` is (start offset of that physical line in the source, line content). The
    separator space inserted when joining lines maps to the start of the next line, so the offsets
    recovered later still point into the original text.
    """
    out: list[str] = []
    idx: list[int] = []
    for k, (base, s) in enumerate(pieces):
        if k > 0:
            out.append(" ")
            idx.append(base)
        i = 1 if s.startswith("_") else 0        # `_Processing`: an artefact of wrapped lines
        while i < len(s):
            m = LINK_RE.match(s, i)
            if m:
                for j, ch in enumerate(m.group(1)):
                    out.append(ch)
                    idx.append(base + m.start(1) + j)
                i = m.end()
                continue
            out.append(s[i])
            idx.append(base + i)
            i += 1
    return "".join(out), idx


def _split_ranges(cleaned: str) -> list[tuple[int, int]]:
    """Split the cleaned text on separators and return the piece ranges (separators excluded)."""
    comma_positions = [m.start() for m in re.finditer(r",", cleaned)]
    semis = [m.start() for m in re.finditer(r";", cleaned)]

    if semis:
        cuts = [0] + [p + 1 for p in semis] + [len(cleaned)]
    elif len(comma_positions) >= 4:
        cuts = [0] + [p + 1 for p in comma_positions] + [len(cleaned)]
    elif comma_positions:
        parts = [cleaned[a:b] for a, b in zip([0] + [p + 1 for p in comma_positions],
                                              [p for p in comma_positions] + [len(cleaned)])]
        short = all(len(p.split()) <= 5 for p in parts if p.strip())
        if short and len(parts) >= 2:
            cuts = [0] + [p + 1 for p in comma_positions] + [len(cleaned)]
        else:
            cuts = [0, len(cleaned)]
    else:
        cuts = [0, len(cleaned)]

    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]


def _trim(text: str, ca: int, cb: int) -> tuple[str, int, int]:
    """Strip a leading and/or, surrounding whitespace and trailing punctuation, adjusting offsets.

    Whenever the text gets shorter the offsets must shrink with it, otherwise char_start/char_end no
    longer point back into the source.
    """
    t = text
    m = re.match(r"^(?:and|or)\s+", t, re.I)
    if m:
        t = t[m.end():]
        ca += m.end()
    lead = len(t) - len(t.lstrip())
    t = t.lstrip()
    ca += lead
    if t.rstrip().endswith(":"):              # a lead-in such as "...include:", not a chunk
        return "", ca, cb
    core = t.rstrip()
    removed_tail = len(t) - len(core)
    t = core.rstrip(" .;,")
    cb -= removed_tail + (len(core) - len(t))
    t = t.rstrip()
    cb -= 0 if not t else 0
    return t, ca, cb


# --------------------------------------------------------------------- A02 extraction

def research_section(text: str) -> tuple[int, int] | None:
    """Locate the research interests section and return its [start, end) range in the source.

    A blank line does not end the section: several HKU/CUHK pages put a lead-in
    ("My research interests include:") followed by a blank line before the items. The real end is the
    next section heading or a line-count cap.
    """
    m = HEADER_RE.search(text)
    if not m:
        return None
    start = text.find("\n", m.end())
    if start == -1:
        return None
    start += 1
    pos = start
    end = len(text)
    collected = 0
    for line in text[start:].splitlines(keepends=True):
        raw = line.rstrip("\n")
        if raw.strip():
            if STOP_RE.match(raw):
                end = pos
                break
            collected += 1
            if collected > 12:
                end = pos
                break
        pos += len(line)
    return start, end


def extract_chunks(src: RawSource) -> list[ResearchChunk]:
    span = research_section(src.text)
    if span is None:
        return []
    start, end = span
    section = src.text[start:end]

    # Join wrapped lines first: only continuations starting with `_` belong to the previous item
    logical: list[list[tuple[int, str]]] = []
    pos = start
    for line in section.splitlines(keepends=True):
        body = line.rstrip("\n")
        body_start = pos
        pos += len(line)
        if not body.strip():
            continue
        bullet = BULLET_RE.match(body)
        if bullet:
            logical.append([(body_start + bullet.end(), body[bullet.end():].rstrip())])
        elif body.lstrip().startswith("_") and logical:
            offset = body_start + body.index("_") + 1
            logical[-1].append((offset, body.lstrip()[1:].rstrip()))
        else:
            logical.append([(body_start, body.rstrip())])

    line_items: list[tuple[str, int, int]] = []
    for pieces in logical:
        # Consecutive markdown links: every link becomes its own chunk
        if len(pieces) == 1:
            base, content = pieces[0]
            links = list(LINK_RE.finditer(content))
            residual = LINK_RE.sub("", content).strip(" *-•;,.")
            if len(links) >= 2 and len(residual) < 15:
                for m in links:
                    text_part = m.group(1).strip()
                    if text_part:
                        off = base + m.start(1)
                        line_items.append((text_part, off, off + len(m.group(1))))
                continue

        cleaned, cmap = _clean_pieces(pieces)
        for a, b in _split_ranges(cleaned):
            piece = cleaned[a:b]
            if not piece.strip():
                continue
            lead = len(piece) - len(piece.lstrip())
            trail = len(piece) - len(piece.rstrip())
            ca, cb = a + lead, b - trail
            if not cmap or ca >= len(cmap):
                continue
            raw_start = cmap[ca]
            raw_end = cmap[min(cb - 1, len(cmap) - 1)] + 1
            t, raw_start, raw_end = _trim(piece.strip(), raw_start, raw_end)
            if t:
                line_items.append((t, raw_start, raw_end))

    merged: list[tuple[str, int, int]] = []
    for text_part, a, b in line_items:
        if text_part:
            merged.append((text_part, a, b))

    seen: set[str] = set()
    chunks: list[ResearchChunk] = []
    for n, (t, a, b) in enumerate(merged, 1):
        key = t.lower()
        if key in seen or len(t) < 3:
            continue
        seen.add(key)
        chunks.append(ResearchChunk(
            chunk_id=f"c{n}",
            quote=t,
            char_start=a,
            char_end=b,
            source_file=src.filename,
            source_version=f"sha256:{src.sha256}",
        ))
    return chunks[:MAX_CHUNKS]


# --------------------------------------------------------------------- A04 state

def extract_recruitment(src: RawSource) -> RecruitmentStatus:
    for m in re.finditer(r"[^\n]+", src.text):
        line = m.group(0)
        if REC_UNVERIFIED_RE.search(line):
            return RecruitmentStatus(state=RecruitmentState.unknown, checked_at=CHECKED_AT)
    for m in re.finditer(r"[^\n]+", src.text):
        line = m.group(0)
        if REC_CLOSED_RE.search(line):
            return RecruitmentStatus(state=RecruitmentState.confirmed_closed, checked_at=CHECKED_AT,
                                     quote=line.strip()[:200])
    for m in re.finditer(r"[^\n]+", src.text):
        line = m.group(0)
        if REC_OPEN_RE.search(line):
            return RecruitmentStatus(state=RecruitmentState.confirmed_open, checked_at=CHECKED_AT,
                                     quote=line.strip()[:200])
    return RecruitmentStatus(state=RecruitmentState.unknown, checked_at=CHECKED_AT)


def _department(text: str) -> str:
    """Look for `Department of ...` or `Department: ...` in the first 12 lines only.

    Titles such as `Department Chairman` do not count, and the value is cut at the first comma so a
    biography fragment like "... , Regensburg University" is not picked up.
    """
    m = DEPT_RE.search("\n".join(text.splitlines()[:12]))
    if not m:
        return ""
    dept = (m.group(1) or m.group(2) or "").strip()
    dept = re.sub(r"\]\(.*$", "", dept)
    dept = dept.split(",")[0].strip(" .;:")
    return dept[:80]


def _citation_urls(text: str) -> dict[str, str]:
    return dict(re.findall(r"(?m)^\[(S\d+)\]\s+\[[^\n]+?\]\((https?://[^\s)]+)\)", text))


def _faculty_background(text: str) -> tuple[str, str, str]:
    lines = [line.strip() for line in text.splitlines()[:20] if line.strip()]
    position = next((line.split(":", 1)[1].strip() for line in lines
                     if line.startswith(("Position:", "Title:"))), "")
    if not position:
        position = next((line for line in lines[1:] if len(line) <= 110
                         and re.fullmatch(r"(?i)(?:(?:chair|assistant|associate|adjunct|emeritus|research|visiting) )?professor(?:[,; ].*)?", line)
                         and not re.search(r"(?i)\b(joined|received|is a|was)\b", line)), "")
    degree = next((line.partition(":")[2].strip() for line in lines if line.startswith("Education:")), "")
    if not degree:
        degree_lines = [line for line in lines[:10] if len(line) <= 140 and re.match(
            r"(?i)^(?:B\.?[A-Z]{2,4}|M\.?[A-Z]{2,4}|Ph\.?D\.?)(?=[\s,(.;])", line)]
        degree = " · ".join(degree_lines[:3])
    excerpt = ""
    for line in lines:
        if len(line) <= 140:
            continue
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", line)
        career = next((item for item in sentences if len(item) <= 320 and re.search(
            r"(?i)\b(joined|prior to joining|previously|served as|was an? (?:assistant|associate|research))\b", item)), "")
        if career:
            excerpt = career
            break
    return position, degree, excerpt


def _personal_url(text: str) -> str | None:
    """Read an explicitly labelled personal or author homepage, never a publication link."""
    for line in text.splitlines():
        if not re.search(r"(?i)^\s*(?:=>\s*)?(?:\[S\d+\]\s*)?(?:\[|homepage\s*:)", line):
            continue
        link = URL_RE.search(line)
        if link is None:
            continue
        label = line[:link.start()]
        if re.search(r"(?i)\b(personal (?:home\s*page|page|website)|author-maintained homepage|homepage\s*:)", label):
            return link.group().rstrip(".,;")
    return None


def _profile_url(text: str) -> str | None:
    citations = _citation_urls(text)
    if "S1" in citations:
        return citations["S1"]
    for line in text.splitlines()[:15]:
        for m in URL_RE.finditer(line):
            url = m.group(0)
            if "ptag/" in url or "doi.org" in url:
                continue
            return url.rstrip(".,;")
    return None


def normalize_url(url: str | None, fallback: str) -> str:
    if not url:
        return fallback
    u = re.sub(r"^[a-z]+://", "", url.lower())
    u = re.sub(r"^www\.", "", u)
    return u.rstrip("/")


def extract_record(src: RawSource, archived_url: str | None = None) -> tuple[ProfessorRecord, list[ExtractionIssue]]:
    issues: list[ExtractionIssue] = []
    sid = supervisor_id(src.institution, src.display_name)
    chunks = extract_chunks(src)
    depth = ExtractionDepth.fact_extract if "factual extract" in src.text.lower() else ExtractionDepth.full_page

    if not chunks:
        issues.append(ExtractionIssue(sid, "no_research_chunks", src.filename))
        review = ReviewStatus.needs_review
    else:
        review = ReviewStatus.approved

    sparse = 0 < len(chunks) < 2
    if sparse:
        issues.append(ExtractionIssue(sid, "sparse_chunks", f"{len(chunks)} chunk(s)"))

    url = archived_url or _profile_url(src.text)
    citations = _citation_urls(src.text)
    for chunk in chunks:
        line_start = src.text.rfind("\n", 0, chunk.char_start) + 1
        label = re.match(r"\[(S\d+)\]", src.text[line_start:])
        chunk.source_url = citations.get(label[1], url) if label else url
    position, education, career = _faculty_background(src.text)
    record = ProfessorRecord(
        supervisor_id=sid,
        display_name=src.display_name,
        institution=src.institution,
        department=_department(src.text),
        profile_url=url,
        normalized_profile_url=normalize_url(url, f"source/{src.filename}"),
        research_chunks=chunks,
        position=position,
        education=education,
        career_excerpt=career,
        personal_url=_personal_url(src.text),
        extraction_depth=depth,
        rights_status=RightsStatus.quote_ok,
        recruitment=extract_recruitment(src),
        review_status=review,
        sparse=sparse,
        source_version=f"sha256:{src.sha256}",
    )
    return record, issues


def extract_all(profiles: list[RawSource], statements: list[RawSource]) -> tuple[list[ProfessorRecord], CoverageReport]:
    report = CoverageReport(files_total=len(profiles) + len(statements),
                            statements_skipped=len(statements))
    records: list[ProfessorRecord] = []
    counts = {"confirmed_open": 0, "confirmed_closed": 0, "unknown": 0}

    archived_urls = {
        (source.display_name.upper(), slug(name)): url
        for source in statements
        for name, url in re.findall(r"(?m)^([^\r\n]+)\r?\n(https?://[^\s]+)[ \t]*\r?$", source.text)
    }
    for src in profiles:
        record, issues = extract_record(src, archived_urls.get((src.institution, slug(src.display_name))))
        records.append(record)
        report.files_parsed += 1
        report.chunks_total += len(record.research_chunks)
        report.chunks_per_file[src.filename] = len(record.research_chunks)
        if record.sparse:
            report.sparse.append(src.filename)
        if record.review_status is ReviewStatus.needs_review:
            report.needs_review.append(src.filename)
        counts[record.recruitment.state.value] += 1
        for i in issues:
            report.issues.append({"supervisor_id": i.supervisor_id, "code": i.code, "detail": i.detail})

    report.recruitment = counts
    return records, report
