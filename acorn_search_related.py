"""Related ideas and relevance utilities for Forage."""

import json
import re
from collections import defaultdict

from acorn_embeddings import cosine
from acorn_search import stand_out


def cached_vectors(index, config):
    groups = defaultdict(list)

    rows = index.db.execute(
        "SELECT uid, chunk, vector FROM embeddings "
        "WHERE signature=?",
        (config.signature,)
    )

    for uid, chunk, vector in rows:
        groups[uid].append(
            (chunk, json.loads(vector))
        )

    return groups


def all_documents(index):
    cursor = index.db.execute(
        "SELECT uid, kind, title, body, project, "
        "status, reference FROM documents"
    )

    names = [column[0] for column in cursor.description]

    return {
        row[0]: dict(zip(names, row))
        for row in cursor
    }


def best_similarity(left, right):
    best = -1.0

    for _, a in left:
        for _, b in right:
            score = cosine(a, b)

            if score is not None:
                best = max(best, score)

    return best


def related_documents(
    index, config, uid,
    threshold=0.55, limit=20
):
    vectors = cached_vectors(index, config)
    documents = all_documents(index)

    if uid not in vectors:
        return []

    results = []

    for other, chunks in vectors.items():
        if other == uid or other not in documents:
            continue

        if documents[other]["kind"] not in (
            "ticket", "task"
        ):
            continue

        score = best_similarity(
            vectors[uid], chunks
        )

        if score >= threshold:
            item = dict(documents[other])
            item["semantic_score"] = score
            results.append(item)

    return sorted(
        results,
        key=lambda item: item["semantic_score"],
        reverse=True
    )[:limit]


def duplicate_documents(
    index, config, threshold=0.85,
    limit=50, cancelled=lambda: False
):
    vectors = cached_vectors(index, config)
    documents = all_documents(index)

    ids = [
        uid for uid in vectors
        if uid in documents
        and documents[uid]["kind"] in (
            "ticket", "task"
        )
    ]

    results = []

    for i, uid in enumerate(ids):
        if cancelled():
            return []

        for other in ids[i + 1:]:
            if cancelled():
                return []

            score = best_similarity(
                vectors[uid], vectors[other]
            )

            if score < threshold:
                continue

            item = dict(documents[uid])
            item["semantic_score"] = score
            item["duplicate_of"] = dict(
                documents[other]
            )
            results.append(item)

    return sorted(
        results,
        key=lambda item: item["semantic_score"],
        reverse=True
    )[:limit]


def refine_results(
    index, query, mode, filters,
    threshold=0.45, limit=30
):
    if not query.strip():
        return []

    if mode == "keyword":
        return index.keyword(
            query, limit=limit, **filters
        )

    try:
        # Score every candidate: stand_out() compares each match
        # with the query's background, not with a fixed cut-off.
        candidates = index.semantic(
            query, limit=None, **filters
        )

    except Exception as exc:
        index.last_warning = (
            "Semantic search unavailable: "
            + str(exc)
        )

        return index.keyword(
            query, limit=limit, **filters
        )

    semantic = stand_out(candidates, floor=threshold)

    semantic_scores = {
        item["uid"]: item["score"]
        for item in candidates
    }

    relevant = {item["uid"] for item in semantic}

    if mode == "semantic":
        results = []

        for item in semantic:
            item = dict(item)
            item["semantic_score"] = item["score"]
            results.append(item)

        return results[:limit]

    keywords = index.keyword(
        query, limit=100, **filters
    )

    keyword_ids = {
        item["uid"] for item in keywords
    }

    combined = {}
    ranks = defaultdict(float)

    for collection in (keywords, semantic):
        for rank, item in enumerate(collection, 1):
            uid = item["uid"]

            if uid not in keyword_ids and uid not in relevant:
                continue

            combined[uid] = dict(item)
            ranks[uid] += 1 / (60 + rank)

    results = []

    for uid in sorted(
        combined, key=ranks.get, reverse=True
    )[:limit]:
        item = combined[uid]

        if uid in semantic_scores:
            item["semantic_score"] = (
                semantic_scores[uid]
            )

        item["keyword_match"] = uid in keyword_ids
        item["score"] = ranks[uid]
        results.append(item)

    return results


def relevant_snippet(body, query, length=300):
    body = " ".join(body.split())

    if len(body) <= length:
        return body

    terms = {
        word.casefold()
        for word in re.findall(r"\w+", query)
        if len(word) >= 3
        and word.casefold() not in {
            "the", "and", "for", "with",
            "that", "this", "thing", "about"
        }
    }

    if not terms:
        return body[:length] + "…"

    lower = body.casefold()
    candidates = {0}

    for term in terms:
        for match in re.finditer(
            re.escape(term), lower
        ):
            candidates.add(
                max(0, match.start() - 70)
            )

    def score(start):
        window = lower[start:start + length]
        return sum(
            term in window for term in terms
        )

    start = max(
        sorted(candidates),
        key=score
    )

    if start:
        boundary = body.find(" ", start)
        if boundary != -1:
            start = boundary + 1

    end = min(len(body), start + length)

    if end < len(body):
        boundary = body.rfind(" ", start, end)
        if boundary > start:
            end = boundary

    return (
        ("…" if start else "")
        + body[start:end]
        + ("…" if end < len(body) else "")
    )
