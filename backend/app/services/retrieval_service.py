"""Code chunking, vector embeddings (LiteLLM with deterministic semantic-hash fallback),
and hybrid pgvector + keyword + graph retrieval."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any

import litellm
import numpy as np
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import redact_secrets, sanitize_untrusted_code
from app.models import CodeChunk, CodeEntity, CodeRelationship

TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,40}")
CAMEL_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)|\d+")


def _split_identifier_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in TOKEN_RE.findall(text):
        lower = raw.lower()
        tokens.append(lower)
        for part in raw.split("_"):
            if part:
                for sub in CAMEL_RE.findall(part):
                    s = sub.lower()
                    if len(s) >= 2 and s != lower:
                        tokens.append(s)
    return tokens


def compute_local_embedding(text: str, dim: int = settings.EMBEDDING_DIM) -> list[float]:
    """Deterministic 384-d L2-normalized semantic feature-hashing vector (works offline with pgvector)."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _split_identifier_tokens(text[:8000])
    if not tokens:
        return vec.tolist()

    # Unigrams + bigrams + character trigrams for robust code/concept similarity
    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((tok, 1.0))
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append((f"3g:{tok[i:i+3]}", 0.35))
    for i in range(len(tokens) - 1):
        features.append((f"2w:{tokens[i]}_{tokens[i+1]}", 0.7))

    for feat, weight in features:
        h = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if (h[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec.tolist()


def embed_texts(texts: list[str], api_key: str | None = None) -> list[list[float]]:
    """Generate 384-d embeddings via LiteLLM if configured, else deterministic local embeddings."""
    if not texts:
        return []
    effective_key = api_key or settings.OPENAI_API_KEY
    if effective_key and settings.EMBEDDING_MODEL:
        try:
            resp = litellm.embedding(
                model=settings.EMBEDDING_MODEL,
                input=[t[:6000] for t in texts],
                api_key=effective_key,
                dimensions=settings.EMBEDDING_DIM if "text-embedding-3" in settings.EMBEDDING_MODEL else None,
            )
            vectors: list[list[float]] = []
            for item in resp.data:
                emb = np.array(item["embedding"], dtype=np.float32)
                if len(emb) > settings.EMBEDDING_DIM:
                    emb = emb[: settings.EMBEDDING_DIM]
                elif len(emb) < settings.EMBEDDING_DIM:
                    emb = np.pad(emb, (0, settings.EMBEDDING_DIM - len(emb)))
                norm = float(np.linalg.norm(emb))
                if norm > 0:
                    emb /= norm
                vectors.append(emb.tolist())
            return vectors
        except Exception:
            pass
    return [compute_local_embedding(t) for t in texts]


def chunk_source_file(
    rel_path: str,
    language: str,
    raw_content: str,
    entities: list[Any],
    max_chunk_lines: int = 80,
) -> list[dict[str, Any]]:
    """Create symbol-aware code chunks with line ranges and SHA-256 content hashes."""
    cleaned = redact_secrets(raw_content)
    lines = cleaned.splitlines()
    if not lines:
        return []

    chunks: list[dict[str, Any]] = []
    covered_ranges: list[tuple[int, int]] = []

    # 1. Create chunks for significant entities (functions, methods, classes, models, endpoints)
    for ent in entities:
        if ent.entity_type in ("module", "config"):
            continue
        start = max(1, ent.start_line)
        end = min(len(lines), max(start, ent.end_line))
        if end - start > max_chunk_lines:
            end = start + max_chunk_lines
        snippet = "\n".join(lines[start - 1 : end]).strip()
        if not snippet:
            continue
        header = f"# File: {rel_path} (lines {start}-{end}) | {ent.entity_type}: {ent.qualified_name}\n"
        full_text = header + snippet
        chunks.append(
            {
                "file_path": rel_path,
                "start_line": start,
                "end_line": end,
                "language": language,
                "symbol_name": ent.name,
                "content": full_text,
                "token_count": max(1, len(full_text) // 4),
                "content_hash": hashlib.sha256(full_text.encode("utf-8")).hexdigest()[:32],
                "metadata_json": {"entity_type": ent.entity_type, "qualified_name": ent.qualified_name},
            }
        )
        covered_ranges.append((start, end))

    # 2. If file had few/no extracted symbol chunks, slice file into overlapping windows
    if not chunks:
        step = max(20, max_chunk_lines - 10)
        for i in range(0, len(lines), step):
            start = i + 1
            end = min(len(lines), i + max_chunk_lines)
            snippet = "\n".join(lines[start - 1 : end]).strip()
            if not snippet:
                continue
            header = f"# File: {rel_path} (lines {start}-{end})\n"
            full_text = header + snippet
            chunks.append(
                {
                    "file_path": rel_path,
                    "start_line": start,
                    "end_line": end,
                    "language": language,
                    "symbol_name": None,
                    "content": full_text,
                    "token_count": max(1, len(full_text) // 4),
                    "content_hash": hashlib.sha256(full_text.encode("utf-8")).hexdigest()[:32],
                    "metadata_json": {"window_chunk": True},
                }
            )
            if end >= len(lines):
                break

    return chunks


def hybrid_retrieve_code(
    db: Session,
    project_id: str,
    query: str,
    top_k: int = 8,
    preferred_files: list[str] | None = None,
    preferred_symbols: list[str] | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    """Hybrid semantic (pgvector) + keyword + graph neighborhood retrieval.

    Never sends the entire repository to the LLM—retrieves only targeted, verified snippets."""
    query_vec = embed_texts([query], api_key=api_key)[0]
    scored: dict[str, tuple[float, CodeChunk]] = {}

    # 1. Vector similarity search via pgvector cosine distance
    vec_stmt = (
        select(CodeChunk, CodeChunk.embedding.cosine_distance(query_vec).label("dist"))
        .where(CodeChunk.project_id == project_id, CodeChunk.embedding.is_not(None))
        .order_by("dist")
        .limit(top_k * 2)
    )
    for chunk, dist in db.execute(vec_stmt).all():
        sim = max(0.0, 1.0 - float(dist or 1.0))
        scored[chunk.id] = (sim * 0.65, chunk)

    # 2. Keyword & symbol match boost
    keywords = [t for t in _split_identifier_tokens(query) if len(t) >= 3][:8]
    if keywords or preferred_files or preferred_symbols:
        conditions = []
        for kw in keywords[:5]:
            like = f"%{kw}%"
            conditions.append(CodeChunk.symbol_name.ilike(like))
            conditions.append(CodeChunk.file_path.ilike(like))
            conditions.append(CodeChunk.content.ilike(like))
        for pf in (preferred_files or [])[:5]:
            conditions.append(CodeChunk.file_path.ilike(f"%{pf}%"))
        for ps in (preferred_symbols or [])[:5]:
            conditions.append(CodeChunk.symbol_name.ilike(f"%{ps}%"))

        if conditions:
            kw_chunks = db.scalars(
                select(CodeChunk)
                .where(CodeChunk.project_id == project_id, or_(*conditions))
                .limit(top_k * 2)
            ).all()
            for chunk in kw_chunks:
                boost = 0.25
                if preferred_files and any(pf in chunk.file_path for pf in preferred_files):
                    boost += 0.35
                if preferred_symbols and chunk.symbol_name and chunk.symbol_name in preferred_symbols:
                    boost += 0.35
                prev_score = scored[chunk.id][0] if chunk.id in scored else 0.0
                scored[chunk.id] = (prev_score + boost, chunk)

    ranked = sorted(scored.values(), key=lambda x: x[0], reverse=True)[:top_k]
    chunks_out: list[dict[str, Any]] = []
    symbols_found: set[str] = set()

    for score, chunk in ranked:
        if chunk.symbol_name:
            symbols_found.add(chunk.symbol_name)
        chunks_out.append(
            {
                "id": chunk.id,
                "file_path": chunk.file_path,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
                "language": chunk.language,
                "symbol_name": chunk.symbol_name,
                "score": round(score, 4),
                "content": chunk.content,
                "sanitized_content": sanitize_untrusted_code(chunk.content, source_label=f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}"),
            }
        )

    # 3. Graph neighborhood expansion for retrieved symbols
    relationships_out: list[dict[str, Any]] = []
    if symbols_found:
        rels = db.scalars(
            select(CodeRelationship)
            .where(
                CodeRelationship.project_id == project_id,
                or_(
                    CodeRelationship.source_name.in_(list(symbols_found)),
                    CodeRelationship.target_name.in_(list(symbols_found)),
                ),
            )
            .limit(20)
        ).all()
        for r in rels:
            relationships_out.append(
                {
                    "source": r.source_name,
                    "target": r.target_name,
                    "type": r.relationship_type,
                    "is_inferred": r.is_inferred,
                    "evidence_file": r.evidence_file,
                    "evidence_line": r.evidence_line,
                }
            )

    return {
        "chunks": chunks_out,
        "relationships": relationships_out,
        "retrieved_count": len(chunks_out),
    }


def get_valid_project_references(db: Session, project_id: str) -> tuple[set[str], set[str]]:
    """Return sets of real file paths and symbol names in this project for citation faithfulness checks."""
    files = set(
        db.scalars(select(CodeEntity.file_path).where(CodeEntity.project_id == project_id).distinct()).all()
    )
    symbols = set(
        db.scalars(select(CodeEntity.name).where(CodeEntity.project_id == project_id).distinct()).all()
    )
    return files, symbols
