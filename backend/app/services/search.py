"""Pure-Python TF-IDF + Cosine Similarity semantic search engine.

Zero heavy binary dependencies (works everywhere cleanly).
In PostgreSQL production deployments with pgvector, cosine distance columns can plug directly in.
"""

import math
import re
from collections import Counter
from typing import Any

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "into",
    "that", "this", "it", "its", "or", "and", "not", "no", "but", "if", "when",
    "then", "than", "so", "can", "will", "has", "have", "had", "do", "does",
    "did", "after", "before", "during", "while", "about", "our", "we", "user",
}

TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_\-./]*")


def tokenize(text: str) -> list[str]:
    if not text:
        return []
    tokens = []
    for raw in TOKEN_RE.findall(text.lower()):
        # Split dotted/slashed paths too so component tokens match well
        parts = re.split(r"[/._\-]+", raw)
        for p in ([raw] if len(parts) > 1 else []) + parts:
            if len(p) >= 2 and p not in STOPWORDS:
                tokens.append(p)
    return tokens


def compute_tfidf_vectors(docs: list[str]) -> tuple[list[dict[str, float]], dict[str, float]]:
    tokenized = [tokenize(d) for d in docs]
    n_docs = max(len(tokenized), 1)
    df: Counter[str] = Counter()
    for toks in tokenized:
        for t in set(toks):
            df[t] += 1
    idf = {t: math.log((1 + n_docs) / (1 + freq)) + 1.0 for t, freq in df.items()}

    vectors: list[dict[str, float]] = []
    for toks in tokenized:
        tf = Counter(toks)
        total = max(len(toks), 1)
        vec = {t: (c / total) * idf.get(t, 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({t: v / norm for t, v in vec.items()})
    return vectors, idf


def cosine_similarity_vec(v1: dict[str, float], v2: dict[str, float]) -> float:
    if not v1 or not v2:
        return 0.0
    if len(v1) > len(v2):
        v1, v2 = v2, v1
    dot = sum(val * v2.get(term, 0.0) for term, val in v1.items())
    return round(min(max(dot, 0.0), 1.0), 4)


def text_similarity(query: str, target: str) -> float:
    vecs, _ = compute_tfidf_vectors([query, target])
    return cosine_similarity_vec(vecs[0], vecs[1])


def rank_documents(
    query: str,
    documents: list[dict[str, Any]],
    text_key: str = "content",
    title_key: str = "title",
    top_k: int = 5,
    min_score: float = 0.08,
) -> list[dict[str, Any]]:
    """Rank candidate documents against query using TF-IDF cosine similarity + keyword bonus."""
    if not documents or not query.strip():
        return []
    corpus = [
        f"{d.get(title_key, '')} {d.get(title_key, '')} {' '.join(d.get('tags', []))} {d.get(text_key, '')}"
        for d in documents
    ]
    all_docs = [query] + corpus
    vectors, _ = compute_tfidf_vectors(all_docs)
    q_vec = vectors[0]
    q_tokens = set(tokenize(query))

    scored: list[dict[str, Any]] = []
    for doc, d_vec in zip(documents, vectors[1:]):
        sim = cosine_similarity_vec(q_vec, d_vec)
        doc_tokens = set(tokenize(f"{doc.get(title_key, '')} {' '.join(doc.get('tags', []))}"))
        overlap = len(q_tokens & doc_tokens)
        keyword_boost = min(0.18, overlap * 0.03)
        final_score = round(min(1.0, sim + keyword_boost), 4)
        if final_score >= min_score:
            entry = dict(doc)
            entry["similarity_score"] = final_score
            entry["matched_terms"] = sorted(list(q_tokens & doc_tokens))[:8]
            scored.append(entry)

    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    return scored[:top_k]
