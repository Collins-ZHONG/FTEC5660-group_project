"""A01：只读 TXT 输入适配器。

只读取 data/profs_original 下的档案，区分 27 位导师文件与 3 份 statemen-* 说明；
不访问网络、不写文件、不把正文写进日志。
"""

from __future__ import annotations

import hashlib
import pathlib
import re
from dataclasses import dataclass

STATEMENT_PREFIX = "statemen"
FILENAME_RE = re.compile(r"^(?P<institution>[A-Za-z]+)-(?P<name>.+)\.txt$")


class SourceReadError(Exception):
    """带错误码的读取失败，供 API 层直接转成响应。"""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class RawSource:
    path: pathlib.Path
    filename: str
    institution: str
    display_name: str
    text: str
    sha256: str
    is_statement: bool


def slug(text: str) -> str:
    s = text.lower().replace(",", " ").replace(".", " ")
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def supervisor_id(institution: str, name: str) -> str:
    return f"s_{institution.lower()}_{slug(name)}"


def list_files(directory: pathlib.Path) -> list[pathlib.Path]:
    if not directory.is_dir():
        raise SourceReadError("source_dir_missing", str(directory))
    files = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == ".txt")
    if not files:
        raise SourceReadError("source_dir_empty", str(directory))
    return files


def read_one(path: pathlib.Path) -> RawSource:
    m = FILENAME_RE.match(path.name)
    if not m:
        raise SourceReadError("unexpected_filename", path.name)
    try:
        raw = path.read_bytes()
    except OSError as e:                                   # noqa: BLE001
        raise SourceReadError("unreadable_file", f"{path.name}: {e}") from e
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", "replace")

    name = m.group("name").strip()
    return RawSource(
        path=path,
        filename=path.name,
        institution=m.group("institution").upper(),
        display_name=name,
        text=text,
        sha256=hashlib.sha256(raw).hexdigest()[:16],
        is_statement=path.name.lower().startswith(STATEMENT_PREFIX),
    )


def read_all(directory: pathlib.Path) -> tuple[list[RawSource], list[dict]]:
    """返回 (导师档案, 说明文件)。读取失败抛 SourceReadError。"""
    profiles: list[RawSource] = []
    statements: list[RawSource] = []
    for p in list_files(directory):
        src = read_one(p)
        if src.is_statement:
            statements.append(src)
        else:
            profiles.append(src)
    return profiles, statements
