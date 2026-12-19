"""Ground the agent in Microsoft's public support documentation.

Microsoft publishes the troubleshooting articles behind learn.microsoft.com/troubleshoot as Markdown in
the public GitHub repository MicrosoftDocs/SupportArticles-docs (CC-BY-4.0). This command downloads the
product areas the agent handles, converts each article into version-stamped sections, and indexes them
as global grounding sources next to the bundled demo corpus.

Usage (from backend/):
    uv run python -m app.msdocs sync                      # default products, latest main
    uv run python -m app.msdocs sync --products exchange,entra
    uv run python -m app.msdocs sync --max-docs 200       # quick trial
    uv run python -m app.msdocs sync --source C:\\src\\SupportArticles-docs   # use an existing clone
    uv run python -m app.msdocs sync --if-empty            # only if nothing is indexed yet
    uv run python -m app.msdocs status
    uv run python -m app.msdocs remove

Needs git on PATH (Git for Windows on Windows). The first sync downloads about 20 MB of Markdown into
backend/.cache/msdocs (or MSDOCS_CACHE_DIR); later syncs only fetch what changed. Re-running a sync
replaces the previously indexed Microsoft articles (the bundled demo corpus is kept), so it is safe to
run on a schedule.
"""

from __future__ import annotations

import argparse
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import SessionLocal, init_db
from app.models import Chunk, GroundingSource
from app.services.rag import index_sections

REPO = "MicrosoftDocs/SupportArticles-docs"
REPO_URL = f"https://github.com/{REPO}.git"
BRANCH = "main"
LEARN = "https://learn.microsoft.com/en-us"
# Override with MSDOCS_CACHE_DIR (e.g. C:\\msdocs) if the repo sits in a deep Windows path: the longest
# article path is about 140 characters and Windows limits full paths to 260 by default.
CACHE_DIR = Path(os.environ.get("MSDOCS_CACHE_DIR") or Path(__file__).resolve().parent.parent / ".cache" / "msdocs")

# Each docset in the repo publishes under its own Learn base path.
DOCSET_URL_BASE = {
    "support": "/troubleshoot",
    "Exchange": "/troubleshoot/exchange",
    "Teams": "/troubleshoot/microsoftteams",
    "SharePoint": "/troubleshoot/sharepoint",
    "Microsoft365": "/troubleshoot/microsoft-365",
    "Outlook": "/troubleshoot/outlook",
    "Office": "/troubleshoot/office",
}
# Docsets whose first sub-folder is a build source folder that is not part of the URL.
DOCSET_STRIPS_SOURCE = {"Exchange", "SharePoint", "Microsoft365", "Outlook", "Office"}


@dataclass(frozen=True)
class ProductArea:
    key: str
    product: str  # must match Ticket.product so retrieval gives the product boost
    folders: tuple[str, ...]


PRODUCT_AREAS: dict[str, ProductArea] = {
    a.key: a
    for a in [
        ProductArea("exchange", "Exchange Online", ("Exchange/ExchangeOnline", "Exchange/ExchangeHybrid")),
        ProductArea("entra", "Entra ID", ("support/entra/entra-id",)),
        ProductArea("intune", "Intune", ("support/mem/intune",)),
        ProductArea("teams", "Teams", ("Teams",)),
        ProductArea("sharepoint", "SharePoint", ("SharePoint/SharePointOnline", "SharePoint/OneDrive")),
        ProductArea("m365", "Microsoft 365", ("Microsoft365/admin",)),
        ProductArea("outlook", "Outlook", ("Outlook/classic-outlook-for-windows", "Outlook/new-outlook-for-windows")),
    ]
}
DEFAULT_PRODUCTS = ("exchange", "entra", "intune", "teams", "sharepoint", "m365")

MAX_CHUNK_CHARS = 2400
SKIP_NAMES = {"index.md", "toc.md", "readme.md"}


# ---------------- fetching ----------------

def _git(*args: str, cwd: Path | None = None) -> str:
    if shutil.which("git") is None:
        raise SystemExit("git is not on PATH. Install Git (https://git-scm.com/downloads) or pass --source.")
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout.strip()


def fetch_repo(folders: list[str], dest: Path = CACHE_DIR) -> tuple[Path, str]:
    """Shallow, sparse checkout of only the Markdown under ``folders``. Returns (path, commit sha)."""
    patterns = [f"/{f}/**/*.md" for f in folders]
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        print(f"Cloning {REPO} (Markdown only) into {dest} ...", flush=True)
        _git(
            "-c", "core.longpaths=true", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout",
            "--branch", BRANCH, REPO_URL, str(dest),
        )
        _git("config", "core.longpaths", "true", cwd=dest)
    else:
        print(f"Updating {dest} ...", flush=True)
        _git("fetch", "--depth", "1", "origin", BRANCH, cwd=dest)
    _git("sparse-checkout", "set", "--no-cone", *patterns, cwd=dest)
    _git("checkout", "--force", "--detach", f"origin/{BRANCH}", cwd=dest)
    return dest, _git("rev-parse", "HEAD", cwd=dest)


def local_commit(source: Path) -> str:
    try:
        return _git("rev-parse", "HEAD", cwd=source)
    except SystemExit:
        return "local"


# ---------------- converting ----------------

_FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_INCLUDE = re.compile(r"\[!INCLUDE\s*\[[^\]]*\]\([^)]*\)\]", re.I)
_IMAGE_BLOCK = re.compile(r":::image\b.*?(?::::image-end:::|:::)", re.S)
_TRIPLE_COLON = re.compile(r"^\s*:::.*$", re.M)
_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_HTML_ANCHOR = re.compile(r"<a\s+(?:name|id)=[^>]*>\s*</a>", re.I)
_ALERT = re.compile(r"^(\s*>\s*)\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", re.M | re.I)
_DIV = re.compile(r"^\s*>\s*\[!div[^\]]*\]\s*$", re.M | re.I)
_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(\s+\"[^\"]*\")?\)")
_H2 = re.compile(r"^##\s+(.+?)\s*#*\s*$")


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Top-level scalar keys of the YAML front matter (enough for title/description/date/redirects)."""
    m = _FRONTMATTER.match(text)
    if not m:
        return {}, text
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if line and not line[0].isspace() and ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip("'\"")
    return meta, text[m.end():]


def learn_url(repo_path: str) -> str | None:
    """Map a repo path (e.g. Teams/teams-sign-in/sign-in-loop.md) to its learn.microsoft.com URL."""
    parts = repo_path.split("/")
    docset = parts[0]
    base = DOCSET_URL_BASE.get(docset)
    if base is None:
        return None
    rest = parts[2:] if docset in DOCSET_STRIPS_SOURCE else parts[1:]
    if not rest:
        return None
    slug = "/".join(rest)
    slug = slug[:-3] if slug.endswith(".md") else slug
    return f"{LEARN}{base}/{slug}"


def _absolute_link(target: str, repo_path: str) -> str:
    if target.startswith(("http://", "https://", "mailto:")):
        return target
    if target.startswith("#"):
        return (learn_url(repo_path) or "") + target
    if target.startswith("/"):
        return LEARN + target
    path, _, anchor = target.partition("#")
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(repo_path), path))
    url = learn_url(resolved) if resolved.endswith(".md") else None
    if url is None:
        return target
    return url + (f"#{anchor}" if anchor else "")


def clean_markdown(body: str, repo_path: str) -> str:
    """Strip Learn-specific markup the model doesn't need and make every link absolute."""
    body = _COMMENT.sub("", body)
    body = _INCLUDE.sub("", body)  # includes in this repo are boilerplate disclaimers and feedback blurbs
    body = _IMAGE_BLOCK.sub("", body)
    body = _TRIPLE_COLON.sub("", body)  # zone pivots, row/column layout markers
    body = _MD_IMAGE.sub("", body)
    body = _HTML_ANCHOR.sub("", body)
    body = _DIV.sub("", body)
    body = _ALERT.sub(lambda m: f"{m.group(1)}**{m.group(2).capitalize()}:**", body)
    body = _LINK.sub(lambda m: f"[{m.group(1)}]({_absolute_link(m.group(2), repo_path)})", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def _split_long(section: str, content: str) -> list[tuple[str, str]]:
    if len(content) <= MAX_CHUNK_CHARS:
        return [(section, content)]
    parts: list[str] = []
    buf = ""
    for para in re.split(r"\n\s*\n", content):
        if buf and len(buf) + len(para) + 2 > MAX_CHUNK_CHARS:
            parts.append(buf)
            buf = para
        else:
            buf = f"{buf}\n\n{para}" if buf else para
    if buf:
        parts.append(buf)
    return [(section if i == 0 else f"{section} (part {i + 1})", p) for i, p in enumerate(parts)]


def split_sections(body: str, summary: str = "") -> tuple[str | None, list[tuple[str, str]]]:
    """Split on H2 headings. Returns (H1 title if any, [(section, content)])."""
    title = None
    sections: list[tuple[str, str]] = []
    current, buf = "Overview", [summary] if summary else []
    in_code = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if not in_code and title is None and line.startswith("# "):
            title = line[2:].strip()
            continue
        m = None if in_code else _H2.match(line)
        if m:
            text = "\n".join(buf).strip()
            if text:
                sections.extend(_split_long(current, text))
            current, buf = m.group(1).strip(), []
        else:
            buf.append(line)
    text = "\n".join(buf).strip()
    if text:
        sections.extend(_split_long(current, text))
    return title, sections


@dataclass
class Article:
    meta: dict[str, str]
    sections: list[tuple[str, str]]


def convert_article(text: str, repo_path: str, *, product: str, version: str) -> Article | None:
    fm, body = parse_frontmatter(text)
    if fm.get("redirect_url") or not body.strip():
        return None
    body = clean_markdown(body, repo_path)
    h1, sections = split_sections(body, summary=fm.get("description", ""))
    sections = [(s, c) for s, c in sections if len(c) >= 40]
    if not sections:
        return None
    meta = {
        "repo": REPO,
        "path": repo_path,
        "version": f"{fm.get('ms.date', 'undated')}@{version[:10]}",
        "title": fm.get("title") or h1 or posixpath.basename(repo_path)[:-3],
        "product": product,
        "license": "CC-BY-4.0",
        "url": learn_url(repo_path) or "",
    }
    return Article(meta=meta, sections=sections)


def iter_articles(root: Path, areas: list[ProductArea]) -> Iterator[tuple[str, ProductArea]]:
    for area in areas:
        for folder in area.folders:
            base = root / folder
            if not base.is_dir():
                print(f"  (skipped {folder}: not found in source)", flush=True)
                continue
            for path in sorted(base.rglob("*.md")):
                rel = path.relative_to(root).as_posix()
                if path.name.lower() in SKIP_NAMES or "/includes/" in f"/{rel}" or "/media/" in f"/{rel}":
                    continue
                yield rel, area


# ---------------- indexing ----------------

def _synced():  # type: ignore[no-untyped-def]
    """Sources this command created. The bundled demo corpus cites the same repo but carries a
    ``demo-snapshot-*`` version, while synced articles are stamped ``<ms.date>@<commit>``."""
    return (
        (GroundingSource.repo_or_name == REPO)
        & GroundingSource.tenant_id.is_(None)
        & GroundingSource.version_stamp.contains("@")
    )


def remove_indexed(session: Session) -> int:
    ids = select(GroundingSource.id).where(_synced())
    session.execute(delete(Chunk).where(Chunk.source_id.in_(ids)))
    n = session.execute(delete(GroundingSource).where(_synced())).rowcount  # type: ignore[attr-defined]
    return int(n or 0)


def sync(
    session: Session, root: Path, areas: list[ProductArea], *, version: str, max_docs: int | None = None
) -> dict[str, int]:
    removed = remove_indexed(session)
    counts: dict[str, int] = {}
    docs = chunks = skipped = 0
    for rel, area in iter_articles(root, areas):
        if max_docs is not None and docs >= max_docs:
            break
        article = convert_article(
            (root / rel).read_text(encoding="utf-8", errors="replace"), rel, product=area.product, version=version
        )
        if article is None:
            skipped += 1
            continue
        index_sections(session, article.meta, article.sections, tenant_id=None)
        docs += 1
        chunks += len(article.sections)
        counts[area.product] = counts.get(area.product, 0) + 1
        if docs % 250 == 0:
            print(f"  indexed {docs} articles ...", flush=True)
    return {"removed": removed, "articles": docs, "chunks": chunks, "skipped": skipped, **counts}


def status(session: Session) -> list[tuple[str, int, str]]:
    rows = session.execute(
        select(GroundingSource.product, func.count(GroundingSource.id), func.max(GroundingSource.version_stamp))
        .where(_synced())
        .group_by(GroundingSource.product)
    ).all()
    return [(r[0], int(r[1]), str(r[2])) for r in rows]


def _areas(arg: str) -> list[ProductArea]:
    keys = [k.strip().lower() for k in arg.split(",") if k.strip()]
    unknown = [k for k in keys if k not in PRODUCT_AREAS]
    if unknown:
        raise SystemExit(f"Unknown product(s) {unknown}. Choose from: {', '.join(PRODUCT_AREAS)}")
    return [PRODUCT_AREAS[k] for k in keys]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.msdocs", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_sync = sub.add_parser("sync", help="download and index Microsoft support articles")
    p_sync.add_argument("--products", default=",".join(DEFAULT_PRODUCTS),
                        help=f"comma-separated, from: {', '.join(PRODUCT_AREAS)} (default: %(default)s)")
    p_sync.add_argument("--source", type=Path, help="existing local clone of SupportArticles-docs (skips git)")
    p_sync.add_argument("--max-docs", type=int, help="index at most this many articles (for a quick trial)")
    p_sync.add_argument("--if-empty", action="store_true", help="do nothing if Microsoft articles are already indexed")
    sub.add_parser("status", help="show what is indexed")
    sub.add_parser("remove", help="remove all indexed Microsoft articles")
    args = parser.parse_args(argv)

    init_db()
    with SessionLocal() as session:
        if args.cmd == "status":
            rows = status(session)
            if not rows:
                print("No Microsoft support articles indexed. Run: uv run python -m app.msdocs sync")
            for product, n, version in rows:
                print(f"{product:<16} {n:>5} articles  (commit {version.rsplit('@', 1)[-1]})")
            return
        if args.cmd == "remove":
            n = remove_indexed(session)
            session.commit()
            print(f"Removed {n} Microsoft support articles.")
            return

        if args.if_empty and status(session):
            print("Microsoft support articles already indexed; skipping (run `sync` without --if-empty to refresh).")
            return
        areas = _areas(args.products)
        folders = [f for a in areas for f in a.folders]
        started = time.perf_counter()
        if args.source:
            root, version = args.source.resolve(), local_commit(args.source.resolve())
        else:
            root, version = fetch_repo(folders)
        print(f"Indexing {', '.join(a.product for a in areas)} from {REPO}@{version[:10]} ...", flush=True)
        result = sync(session, root, areas, version=version, max_docs=args.max_docs)
        session.commit()
    print(
        f"Done in {time.perf_counter() - started:.0f}s: {result['articles']} articles, {result['chunks']} sections "
        f"indexed ({result['removed']} previous articles replaced, {result['skipped']} redirects or empty skipped)."
    )
    for a in areas:
        print(f"  {a.product:<16} {result.get(a.product, 0):>5}")
    print("A running API picks up the new corpus on its next query; no restart needed.")


if __name__ == "__main__":
    main(sys.argv[1:])
