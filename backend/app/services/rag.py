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

from sqlalchemy import or_, select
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
    source = GroundingSource(
        tenant_id=tenant_id,
        repo_or_name=meta.get("repo") or default_repo or "tenant-runbook",
        doc_path=meta.get("path") or doc_path or meta.get("title", "runbook"),
        version_stamp=version_stamp or meta.get("version") or "v1",
        license=meta.get("license") or ("tenant-private" if tenant_id else "CC-BY-4.0"),
        title=meta.get("title", "Untitled"),
        product=meta.get("product", "General"),
        url=meta.get("url"),
    )
    session.add(source)
    session.flush()
    for section, content in sections:
        session.add(
            Chunk(
                source_id=source.id,
                tenant_id=tenant_id,
                section=section,
                content=content,
                embedding=embed(f"{source.title} {section} {content}"),
            )
        )
    session.flush()
    return source


def index_global_corpus(session: Session) -> int:
    count = 0
    for path in sorted(CORPUS_DIR.glob("*.md")):
        index_document(session, path.read_text(), tenant_id=None)
        count += 1
    return count


# ---------------- retrieval ----------------

def _bm25_scores(query_tokens: list[str], docs: list[list[str]], k1: float = 1.4, b: float = 0.75) -> list[float]:
    n = len(docs)
    if n == 0:
        return []
    avgdl = sum(len(d) for d in docs) / n or 1.0
    df: dict[str, int] = {}
    for d in docs:
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    scores = []
    for d in docs:
        tf: dict[str, int] = {}
        for t in d:
            tf[t] = tf.get(t, 0) + 1
        s = 0.0
        for q in set(query_tokens):
            if q not in tf:
                continue
            idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
            s += idf * tf[q] * (k1 + 1) / (tf[q] + k1 * (1 - b + b * len(d) / avgdl))
        scores.append(s)
    return scores


def retrieve(
    session: Session, query: str, *, tenant_id: str, product: str | None = None, k: int = 8
) -> list[Retrieved]:
    """Hybrid retrieval restricted to global chunks plus the requesting tenant's private chunks."""
    rows = session.execute(
        select(Chunk, GroundingSource)
        .join(GroundingSource, Chunk.source_id == GroundingSource.id)
        .where(or_(Chunk.tenant_id.is_(None), Chunk.tenant_id == tenant_id))
    ).all()
    if not rows:
        return []
    # Defence in depth: never trust the query alone for isolation.
    pairs = [(c, s) for c, s in rows if c.tenant_id in (None, tenant_id)]
    if not pairs:
        return []
    qtok = tokenize(query)
    qvec = embed(query)
    docs = [tokenize(f"{s.title} {c.section} {c.content}") for c, s in pairs]
    bm = _bm25_scores(qtok, docs)
    top_bm = max(bm) or 1.0
    scored: list[Retrieved] = []
    for (c, s), b in zip(pairs, bm, strict=True):
        score = 0.55 * (b / top_bm) + 0.45 * max(0.0, cosine(qvec, list(c.embedding)))
        if product and s.product == product:
            score += 0.15
        scored.append(
            Retrieved(
                chunk_id=c.id, source_id=s.id, tenant_id=c.tenant_id, repo_or_name=s.repo_or_name,
                doc_path=s.doc_path, section=c.section, version_stamp=s.version_stamp, license=s.license,
                title=s.title, url=s.url, content=c.content, score=round(score, 4),
            )
        )
    scored.sort(key=lambda r: r.score, reverse=True)
    return [r for r in scored[:k] if r.score > 0.05]
