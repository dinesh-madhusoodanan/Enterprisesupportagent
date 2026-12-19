"""Version-stamped hybrid retrieval (R-3).

* Every chunk stores repo, document path, section, version stamp and license.
* Global public chunks have tenant_id = NULL; tenant-private chunks are only ever visible to the
  same tenant_id. The isolation filter is applied in the SQL query, before scoring.
* Hybrid score = 0.55 * BM25 (normalised) + 0.45 * cosine(embedding), plus a small product boost.
* Embeddings: a deterministic 1536-dim hashed bag-of-words + bigram encoder so the stack runs with
  no external embedding API. On PostgreSQL the vectors are stored in a pgvector column (HNSW-ready);
  swapping in a learned embedding model only changes ``embed``.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import EMBEDDING_DIM, Chunk, GroundingSource

CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus"
_TOKEN = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")
_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "are", "be", "with", "by",
    "it", "that", "this", "as", "at", "from", "our", "we", "you", "your", "can", "not", "no", "all",
    "when", "if", "then", "has", "have", "was", "were", "they", "their", "any", "but",
}


def tokenize(text: str) -> list[str]:
    tokens = []
    for t in _TOKEN.findall(text.lower()):
        if t in _STOP:
            continue
        tokens.append(t)
        # Also index the parts of compound tokens: "get-messagetrace" -> "get", "messagetrace".
        if "-" in t or "." in t:
            tokens.extend(p for p in re.split(r"[.\-]", t) if p and p not in _STOP)
    return tokens


def embed(text: str) -> list[float]:
    vec = [0.0] * EMBEDDING_DIM
    toks = tokenize(text)
    grams = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)]
    for g in grams:
        h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big")
        idx = h % EMBEDDING_DIM
        vec[idx] += 1.0 if (h >> 63) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


@dataclass
class Retrieved:
    chunk_id: str
    source_id: str
    tenant_id: str | None
    repo_or_name: str
    doc_path: str
    section: str
    version_stamp: str
    license: str
    title: str
    url: str | None
    content: str
    score: float

    def citation(self, number: int) -> dict:
        return {
            "n": number,
            "chunk_id": self.chunk_id,
            "repo": self.repo_or_name,
            "path": self.doc_path,
            "section": self.section,
            "version": self.version_stamp,
            "license": self.license,
            "title": self.title,
            "url": self.url,
            "scope": "tenant" if self.tenant_id else "global",
            "excerpt": self.content[:400],
        }


# ---------------- indexing ----------------

def parse_markdown_doc(text: str) -> tuple[dict, list[tuple[str, str]]]:
    meta: dict[str, str] = {}
    body = text
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    sections: list[tuple[str, str]] = []
    current = "Overview"
    buf: list[str] = []
    for line in body.strip().splitlines():
        if line.startswith("## "):
            if buf:
                sections.append((current, "\n".join(buf).strip()))
            current, buf = line[3:].strip(), []
        else:
            buf.append(line)
    if buf and "\n".join(buf).strip():
        sections.append((current, "\n".join(buf).strip()))
    return meta, sections


def index_document(
    session: Session,
    text: str,
    *,
    tenant_id: str | None,
    default_repo: str | None = None,
    doc_path: str | None = None,
    version_stamp: str | None = None,
) -> GroundingSource:
    meta, sections = parse_markdown_doc(text)
    return index_sections(
        session,
        meta,
        sections,
        tenant_id=tenant_id,
        default_repo=default_repo,
        doc_path=doc_path,
        version_stamp=version_stamp,
    )


def index_sections(
    session: Session,
    meta: dict,
    sections: list[tuple[str, str]],
    *,
    tenant_id: str | None,
    default_repo: str | None = None,
    doc_path: str | None = None,
    version_stamp: str | None = None,
) -> GroundingSource:
    """Store one document and one chunk per (section, content) pair."""
    source = GroundingSource(
        tenant_id=tenant_id,
        repo_or_name=meta.get("repo") or default_repo or "tenant-runbook",
        doc_path=(meta.get("path") or doc_path or meta.get("title", "runbook"))[:300],
        version_stamp=(version_stamp or meta.get("version") or "v1")[:64],
        license=meta.get("license") or ("tenant-private" if tenant_id else "CC-BY-4.0"),
        title=meta.get("title", "Untitled")[:300],
        product=meta.get("product", "General"),
        url=(meta.get("url") or None) and meta["url"][:500],
    )
    session.add(source)
    session.flush()
    for section, content in sections:
        session.add(
            Chunk(
                source_id=source.id,
                tenant_id=tenant_id,
                section=section[:300],
                content=content,
                embedding=embed(f"{source.title} {section} {content}"),
            )
        )
    session.flush()
    return source


def index_global_corpus(session: Session) -> int:
    count = 0
    for path in sorted(CORPUS_DIR.glob("*.md")):
        index_document(session, path.read_text(encoding="utf-8"), tenant_id=None)
        count += 1
    return count


# ---------------- retrieval ----------------

@dataclass
class _IndexedChunk:
    """A chunk as held by the in-process retrieval index: term counts and a sparse embedding."""

    chunk_id: str
    source_id: str
    tenant_id: str | None
    repo_or_name: str
    doc_path: str
    section: str
    version_stamp: str
    license: str
    title: str
    url: str | None
    product: str
    content: str
    tf: dict[str, int]
    length: int
    vec: dict[int, float]


def _indexed(c: Chunk, s: GroundingSource) -> _IndexedChunk:
    toks = tokenize(f"{s.title} {c.section} {c.content}")
    tf: dict[str, int] = {}
    for t in toks:
        tf[t] = tf.get(t, 0) + 1
    vec = {i: float(v) for i, v in enumerate(c.embedding) if v}
    return _IndexedChunk(
        chunk_id=c.id, source_id=s.id, tenant_id=c.tenant_id, repo_or_name=s.repo_or_name, doc_path=s.doc_path,
        section=c.section, version_stamp=s.version_stamp, license=s.license, title=s.title, url=s.url,
        product=s.product, content=c.content, tf=tf, length=len(toks), vec=vec,
    )


# Global (public) chunks are shared by every tenant and can number in the tens of thousands once the
# Microsoft support corpus is synced, so they are tokenised once per process and reused until the
# global corpus changes. Tenant-private chunks are always read fresh.
_GLOBAL_INDEX: dict[str, tuple[tuple, list[_IndexedChunk], dict[str, int]]] = {}


def _global_signature(session: Session) -> tuple:
    row = session.execute(
        select(
            func.count(GroundingSource.id),
            func.min(GroundingSource.indexed_at),
            func.max(GroundingSource.indexed_at),
        ).where(GroundingSource.tenant_id.is_(None))
    ).one()
    chunks = session.scalar(select(func.count(Chunk.id)).where(Chunk.tenant_id.is_(None)))
    return (row[0], str(row[1]), str(row[2]), chunks)


def _global_index(session: Session) -> tuple[list[_IndexedChunk], dict[str, int]]:
    bind = session.get_bind()
    key = str(bind.engine.url)
    sig = _global_signature(session)
    cached = _GLOBAL_INDEX.get(key)
    if cached and cached[0] == sig:
        return cached[1], cached[2]
    rows = session.execute(
        select(Chunk, GroundingSource)
        .join(GroundingSource, Chunk.source_id == GroundingSource.id)
        .where(Chunk.tenant_id.is_(None))
    ).all()
    docs = [_indexed(c, s) for c, s in rows if c.tenant_id is None]
    df: dict[str, int] = {}
    for d in docs:
        for t in d.tf:
            df[t] = df.get(t, 0) + 1
    _GLOBAL_INDEX[key] = (sig, docs, df)
    return docs, df


def retrieve(
    session: Session, query: str, *, tenant_id: str, product: str | None = None, k: int = 8
) -> list[Retrieved]:
    """Hybrid retrieval restricted to global chunks plus the requesting tenant's private chunks."""
    global_docs, global_df = _global_index(session)
    tenant_rows = session.execute(
        select(Chunk, GroundingSource)
        .join(GroundingSource, Chunk.source_id == GroundingSource.id)
        .where(Chunk.tenant_id == tenant_id)
    ).all()
    # Defence in depth: never trust the query alone for isolation.
    tenant_docs = [_indexed(c, s) for c, s in tenant_rows if c.tenant_id == tenant_id]
    docs = global_docs + tenant_docs
    if not docs:
        return []
    df = dict(global_df)
    for d in tenant_docs:
        for t in d.tf:
            df[t] = df.get(t, 0) + 1

    qtok = set(tokenize(query))
    qvec = [(i, v) for i, v in enumerate(embed(query)) if v]
    k1, b = 1.4, 0.75
    n = len(docs)
    avgdl = sum(d.length for d in docs) / n or 1.0
    idf = {q: math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5)) for q in qtok if q in df}
    bm: list[float] = []
    for d in docs:
        s = 0.0
        for q, w in idf.items():
            f = d.tf.get(q)
            if f:
                s += w * f * (k1 + 1) / (f + k1 * (1 - b + b * d.length / avgdl))
        bm.append(s)
    top_bm = max(bm) or 1.0
    scored: list[tuple[float, _IndexedChunk]] = []
    for d, bscore in zip(docs, bm, strict=True):
        cos = sum(v * d.vec.get(i, 0.0) for i, v in qvec)
        score = 0.55 * (bscore / top_bm) + 0.45 * max(0.0, cos)
        if product and d.product == product:
            score += 0.15
        scored.append((round(score, 4), d))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        Retrieved(
            chunk_id=d.chunk_id, source_id=d.source_id, tenant_id=d.tenant_id, repo_or_name=d.repo_or_name,
            doc_path=d.doc_path, section=d.section, version_stamp=d.version_stamp, license=d.license,
            title=d.title, url=d.url, content=d.content, score=score,
        )
        for score, d in scored[:k]
        if score > 0.05
    ]
