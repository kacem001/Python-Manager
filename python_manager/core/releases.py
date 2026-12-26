"""The versions python.org offers, and the smart search over them."""
from __future__ import annotations

import json
import platform
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass

from packaging.version import InvalidVersion, Version

from .shell import AppError, Ctx

INDEX = "https://www.python.org/ftp/python/index-windows.json"


@dataclass(frozen=True)
class Release:
    version: str
    tag: str
    early: bool

    @property
    def short(self) -> str:
        return ".".join(self.version.split(".")[:2])


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "python-manager"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def machine_suffix() -> str:
    return {"arm64": "-arm64", "x86": "-32"}.get(platform.machine().lower(), "-64")


def parse(rows: list[dict]) -> list[Release]:
    end, out = machine_suffix(), {}
    for row in rows:
        if row.get("company") != "PythonCore" or not re.fullmatch(r"pythoncore-\d+\.\d+" + end, row.get("id", "")):
            continue
        text = row["sort-version"]
        try:
            version = Version(text)
        except InvalidVersion:
            continue
        exact = [t for t in row.get("install-for", []) if t.startswith(text)]
        out.setdefault(version, Release(text, exact[0] if exact else row["tag"], version.is_prerelease))
    return [out[v] for v in sorted(out, reverse=True)]


def fetch(ctx: Ctx | None = None) -> list[Release]:
    rows, url, seen = [], INDEX, set()
    while url and url not in seen and len(seen) < 6:
        if ctx:
            ctx.check()
        seen.add(url)
        try:
            page = _get(url)
        except (OSError, ValueError):
            if rows:
                break
            raise AppError("Could not get the version list from python.org. Check your internet and try again.") from None
        rows += page.get("versions", [])
        url = urllib.parse.urljoin(url, page["next"]) if page.get("next") else None
        if url and not url.startswith("https://www.python.org/"):
            break
    return parse(rows)


def search(query: str, releases: list[Release], limit: int = 9) -> list[Release]:
    """Understands '3.15', 'python 3.15.1', 'py315', '3,15', 'newest' and an empty box."""
    q = query.lower().replace(",", ".")
    stable = [r for r in releases if not r.early]
    if re.search(r"new|last|latest", q):
        return stable[:1]
    if re.search(r"beta|alpha|early|test|pre", q):
        return [r for r in releases if r.early][:limit]
    q = re.sub(r"python|version|only|py|v|\s", "", q).strip(".")
    if re.fullmatch(r"3\d{1,2}", q):
        q = "3." + q[1:]
    elif re.fullmatch(r"\d{2}", q):
        q = "3." + q
    if not q:
        first: dict[str, Release] = {}
        for r in stable:
            first.setdefault(r.short, r)
        return list(first.values())[:limit]
    done = {r.short for r in stable}
    if not re.search(r"\d(a|b|rc)", q):      # test versions only matter until the final one is out
        releases = [r for r in releases if not r.early or r.short not in done]
    exact = [r for r in releases if r.version == q or r.short == q]
    if exact:
        return exact[:limit]
    got = [r for r in releases if r.version.startswith(q)]
    if q.count(".") < 2 and len({r.short for r in got}) > 1:     # "3.1" fits many, so show the newest of each
        first = {}
        for r in got:
            first.setdefault(r.short, r)
        got = list(first.values())
    return got[:limit]
