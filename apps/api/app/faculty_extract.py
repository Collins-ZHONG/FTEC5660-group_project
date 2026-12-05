"""A02/A03/A04：研究块抽取、归一化、招募状态与覆盖报告。

三种来源格式（HKU/CUHK 网页复制、HKUST 事实摘录）各自有不同写法：
  * 项目符号            `* Graph Mining and Query Processing`
  * 连续 markdown 链接   `[Causal Inference](url)[Network Modelling](url)`
  * 逗号分隔句子         `Actuarial science, capital allocation, ...`
  * 事实摘录标记         `[S1] Machine learning; Deep learning`
按优先级切分：项目符号 → 换行 → 分号 → 逗号（仅在明显是列表时）。

A03 的约束：每人最多 6 块；原句不截断；块数 < 2 记 sparse；抽不出记 needs_review。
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
from .source_reader import RawSource, supervisor_id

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

# --- A04 招募状态：先判“无法核实”，再判关闭，最后判开放 -------------------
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


# --------------------------------------------------------------------- 文本清理

def _clean_pieces(pieces: list[tuple[int, str]]) -> tuple[str, list[int]]:
    """把一段（可能由多个物理行拼成的）文本清成可展示形式，并记录偏移映射。

    pieces 的每项是 (该物理行在原文中的起始偏移, 行内容)。折行拼接时插入的分隔空格
    映射到下一行的起点，保证后续还原的偏移仍指向原文。
    """
    out: list[str] = []
    idx: list[int] = []
    for k, (base, s) in enumerate(pieces):
        if k > 0:
            out.append(" ")
            idx.append(base)
        i = 1 if s.startswith("_") else 0        # `_Processing` 这类续行伪影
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
    """在清理后的文本里按分隔符切出片段区间（不含分隔符）。"""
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
    """裁掉前导 and/or、首尾空白与尾随标点，并同步修正偏移。

    文本被改短时偏移必须一起改，否则 char_start/char_end 指不回原文。
    """
    t = text
    m = re.match(r"^(?:and|or)\s+", t, re.I)
    if m:
        t = t[m.end():]
        ca += m.end()
    lead = len(t) - len(t.lstrip())
    t = t.lstrip()
    ca += lead
    if t.rstrip().endswith(":"):              # 引导句（"...include:"），不是研究块
        return "", ca, cb
    core = t.rstrip()
    removed_tail = len(t) - len(core)
    t = core.rstrip(" .;,")
    cb -= removed_tail + (len(core) - len(t))
    t = t.rstrip()
    cb -= 0 if not t else 0
    return t, ca, cb


# --------------------------------------------------------------------- A02 抽取

def research_section(text: str) -> tuple[int, int] | None:
    """定位研究方向段落，返回原文的 [start, end) 区间。

    空行不结束段落：HKU/CUHK 多个页面在引导句（"My research interests include:"）之后
    留一个空行才列条目。真正的结束条件是下一节标题或行数上限。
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

    # 先合并物理折行：只有以 `_` 开头的续行才并入上一条（如 `_Processing`）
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
        # 连续 markdown 链接：每个链接各自成为一块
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


# --------------------------------------------------------------------- A04 状态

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
    """只在正文前 12 行找 `Department of ...` 或 `Department: ...`。

    `Department Chairman` 这类头衔不算；截到第一个逗号为止，避免抓到
    "... , Regensburg University" 这种履历片段。
    """
    m = DEPT_RE.search("\n".join(text.splitlines()[:12]))
    if not m:
        return ""
    dept = (m.group(1) or m.group(2) or "").strip()
    dept = re.sub(r"\]\(.*$", "", dept)
    dept = dept.split(",")[0].strip(" .;:")
    return dept[:80]


def _profile_url(text: str) -> str | None:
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


def extract_record(src: RawSource) -> tuple[ProfessorRecord, list[ExtractionIssue]]:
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

    url = _profile_url(src.text)
    record = ProfessorRecord(
        supervisor_id=sid,
        display_name=src.display_name,
        institution=src.institution,
        department=_department(src.text),
        profile_url=url,
        normalized_profile_url=normalize_url(url, f"source/{src.filename}"),
        research_chunks=chunks,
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

    for src in profiles:
        record, issues = extract_record(src)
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
