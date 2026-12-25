"""Forage: private, reusable hybrid search engine."""

import hashlib
import json
import re
import sqlite3

from pathlib import Path
from dataclasses import dataclass, asdict

from acorn_embeddings import (
    EmbeddingProvider,
    EmbeddingError,
    cosine
)


# Words too common to say anything about a document. Dropped from
# keyword queries unless nothing else is left.
STOPWORDS = frozenset("""
a about after all also am an and any are as at be been but by can
could did do does doing for from get got had has have how i if in
into is it its just me my no not now of on or our out over so some
than that the their them then there these they this to too up us
was we were what when where which while who why will with would
you your
""".split())


def stand_out(results, floor=0.45, spread=1.75, margin=0.10,
              population=8):
    """Keep semantic matches that stand out from the background.

    Embedding similarities have no universal scale: with nomic-embed,
    unrelated notes routinely score 0.45 to 0.55, so a fixed cut-off
    either lets everything through or drops good matches. Instead a
    match must clear all of:

      - an absolute floor;
      - the query's background: mean + spread x standard deviation
        of the scores of every candidate document;
      - closeness to the best match: within margin of the top score.

    results must hold the scores of every candidate, not a top-N.
    Tuned on a synthetic corpus: precision rose from 0.07 to 0.87
    while recall of findable matches stayed at 13 of 14.
    """

    if not results:
        return []

    scores = [item["score"] for item in results]
    top = max(scores)
    cutoff = max(floor, top - margin)

    if len(scores) >= population:
        mean = sum(scores) / len(scores)
        deviation = (
            sum((s - mean) ** 2 for s in scores) / len(scores)
        ) ** 0.5
        cutoff = max(cutoff, mean + spread * deviation)
    else:
        # Too few documents for a reliable background: be stricter.
        cutoff = max(cutoff, floor + 0.10)

    return [item for item in results if item["score"] >= cutoff]


@dataclass
class SearchDocument:
    uid: str
    kind: str
    title: str
    body: str = ""
    project: str = ""
    status: str = ""
    reference: str = ""

    @property
    def digest(self):
        return hashlib.sha256(
            json.dumps(
                asdict(self),
                sort_keys=True,
                ensure_ascii=False
            ).encode("utf-8")
        ).hexdigest()

    def embedding_chunks(self, size=1600, overlap=200):
        text = self.body.strip()

        header = (
            f"Title: {self.title}\n"
            f"Project: {self.project}\n"
            f"Type: {self.kind}\n"
        )

        if not text:
            return [header]

        chunks = []
        start = 0

        while start < len(text):
            end = min(start + size, len(text))

            if end < len(text):
                boundary = text.rfind(
                    " ", start + size // 2, end
                )

                if boundary > start:
                    end = boundary

            chunks.append(
                header + text[start:end]
            )

            if end >= len(text):
                break

            start = max(start + 1, end - overlap)

        return chunks


class ForageIndex:

    def __init__(self, path, provider=None):
        self.path = Path(path)
        self.provider = provider or EmbeddingProvider()

        self.db = sqlite3.connect(
            self.path,
            timeout=15
        )

        self.db.row_factory = sqlite3.Row

        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")

        self.last_warning = ""
        self.initialize()

    def initialize(self):
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
                uid TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                project TEXT NOT NULL,
                status TEXT NOT NULL,
                reference TEXT NOT NULL,
                digest TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts
            USING fts5(
                uid UNINDEXED,
                title,
                body,
                project,
                tokenize='unicode61 remove_diacritics 2'
            );

            CREATE TABLE IF NOT EXISTS embeddings (
                uid TEXT NOT NULL,
                chunk INTEGER NOT NULL,
                signature TEXT NOT NULL,
                vector TEXT NOT NULL,

                PRIMARY KEY (uid, chunk, signature),

                FOREIGN KEY (uid)
                    REFERENCES documents(uid)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS embeddings_signature
            ON embeddings(signature);
        """)

        self.db.commit()

    def synchronize(self, documents):
        documents = list(documents)

        incoming = {
            document.uid: document
            for document in documents
        }

        if len(incoming) != len(documents):
            raise ValueError("Duplicate document identifiers")

        existing = {
            row["uid"]: row["digest"]
            for row in self.db.execute(
                "SELECT uid, digest FROM documents"
            )
        }

        removed = set(existing) - set(incoming)

        changed = [
            document
            for document in incoming.values()
            if existing.get(document.uid)
            != document.digest
        ]

        with self.db:
            for uid in removed:
                self.db.execute(
                    "DELETE FROM documents_fts WHERE uid=?",
                    (uid,)
                )

                self.db.execute(
                    "DELETE FROM documents WHERE uid=?",
                    (uid,)
                )

            for document in changed:
                self.db.execute(
                    "DELETE FROM documents_fts WHERE uid=?",
                    (document.uid,)
                )

                self.db.execute(
                    "DELETE FROM embeddings WHERE uid=?",
                    (document.uid,)
                )

                self.db.execute("""
                    INSERT INTO documents (
                        uid, kind, title, body,
                        project, status, reference, digest
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(uid) DO UPDATE SET
                        kind=excluded.kind,
                        title=excluded.title,
                        body=excluded.body,
                        project=excluded.project,
                        status=excluded.status,
                        reference=excluded.reference,
                        digest=excluded.digest
                """, (
                    document.uid,
                    document.kind,
                    document.title,
                    document.body,
                    document.project,
                    document.status,
                    document.reference,
                    document.digest
                ))

                self.db.execute("""
                    INSERT INTO documents_fts (
                        uid, title, body, project
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    document.uid,
                    document.title,
                    document.body,
                    document.project
                ))

        return {
            "documents": len(incoming),
            "changed": len(changed),
            "removed": len(removed)
        }

    def pending_embeddings(self):
        signature = self.provider.config.signature

        return self.db.execute("""
            SELECT COUNT(*) FROM documents d
            WHERE NOT EXISTS (
                SELECT 1 FROM embeddings e
                WHERE e.uid=d.uid
                AND e.signature=?
            )
        """, (signature,)).fetchone()[0]

    def index_embeddings(
        self, progress=None, cancelled=None
    ):
        signature = self.provider.config.signature

        rows = self.db.execute("""
            SELECT d.* FROM documents d
            WHERE NOT EXISTS (
                SELECT 1 FROM embeddings e
                WHERE e.uid=d.uid
                AND e.signature=?
            )
        """, (signature,)).fetchall()

        total = len(rows)
        completed = 0

        for row in rows:
            if cancelled and cancelled():
                break

            document = SearchDocument(**{
                key: row[key]
                for key in (
                    "uid", "kind", "title", "body",
                    "project", "status", "reference"
                )
            })

            vectors = self.provider.embed(
                document.embedding_chunks()
            )

            with self.db:
                self.db.execute("""
                    DELETE FROM embeddings
                    WHERE uid=? AND signature=?
                """, (document.uid, signature))

                self.db.executemany("""
                    INSERT INTO embeddings (
                        uid, chunk, signature, vector
                    )
                    VALUES (?, ?, ?, ?)
                """, [
                    (
                        document.uid,
                        index,
                        signature,
                        json.dumps(vector)
                    )
                    for index, vector in enumerate(vectors)
                ])

            completed += 1

            if progress:
                progress(completed, total)

        return {
            "embedded": completed,
            "remaining": total - completed
        }

    def filters(
        self, kind=None, project=None, status=None
    ):
        clauses = []
        values = []

        for column, value in (
            ("kind", kind),
            ("project", project),
            ("status", status)
        ):
            if value is not None:
                clauses.append(f"d.{column}=?")
                values.append(value)

        return (
            " AND ".join(clauses) or "1=1",
            values
        )

    def keyword(
        self, query, limit=50,
        kind=None, project=None, status=None
    ):
        words = re.findall(
            r"[^\W_]+",
            query,
            flags=re.UNICODE
        )

        if not words:
            return []

        meaningful = [
            word for word in words
            if word.casefold() not in STOPWORDS
            and (len(word) > 1 or word.isdigit())
        ]

        words = meaningful or words

        # Prefix-match real words only: "to"* would match "tooltip",
        # "today" and much else.
        expression = " OR ".join(
            '"' + word.replace('"', '""') + '"'
            + ("*" if len(word) >= 3 else "")
            for word in words
        )

        where, params = self.filters(
            kind, project, status
        )

        rows = self.db.execute(f"""
            SELECT d.*,
                bm25(
                    documents_fts,
                    0.0, 5.0, 1.0, 2.0
                ) AS score
            FROM documents_fts
            JOIN documents d
                ON d.uid=documents_fts.uid
            WHERE documents_fts MATCH ?
            AND {where}
            ORDER BY score
            LIMIT ?
        """, [expression, *params, limit])

        return [dict(row) for row in rows]

    def semantic(
        self, query, limit=50,
        kind=None, project=None, status=None
    ):
        """Score documents against the query, best first.

        limit=None returns every candidate, as stand_out() needs.
        """

        signature = self.provider.config.signature

        where, params = self.filters(
            kind, project, status
        )

        rows = self.db.execute(f"""
            SELECT d.*, e.vector
            FROM embeddings e
            JOIN documents d ON d.uid=e.uid
            WHERE e.signature=?
            AND {where}
        """, [signature, *params]).fetchall()

        if not rows:
            return []

        query_vector = self.provider.embed(
            [query],
            query=True
        )[0]

        best = {}

        for row in rows:
            vector = json.loads(row["vector"])

            score = cosine(query_vector, vector)

            if score is None:
                continue

            uid = row["uid"]

            if (
                uid not in best
                or score > best[uid]["score"]
            ):
                result = dict(row)
                result.pop("vector", None)
                result["score"] = score

                best[uid] = result

        return sorted(
            best.values(),
            key=lambda result: result["score"],
            reverse=True
        )[:limit]

    def search(
        self, query, mode="hybrid", limit=30,
        kind=None, project=None, status=None
    ):
        query = query.strip()
        self.last_warning = ""

        if not query:
            return []

        if mode not in (
            "keyword", "semantic", "hybrid"
        ):
            raise ValueError("Unknown search mode")

        filters = {
            "kind": kind,
            "project": project,
            "status": status
        }

        lexical = []
        semantic = []
        candidates = []

        if mode in ("keyword", "hybrid"):
            lexical = self.keyword(
                query, max(limit * 3, 50), **filters
            )

        if mode in ("semantic", "hybrid"):
            try:
                candidates = self.semantic(
                    query, None, **filters
                )
                semantic = stand_out(candidates)

            except EmbeddingError as exc:
                self.last_warning = (
                    "Embedding service unavailable: "
                    + str(exc)
                )

        if mode == "keyword":
            return lexical[:limit]

        # Embeddings worked, but nothing stood out: say so honestly
        # rather than padding the list with weak matches.
        if mode == "semantic" and candidates:
            return semantic[:limit]

        if mode == "hybrid" and candidates and not semantic:
            return lexical[:limit]

        if mode == "semantic":
            self.last_warning = (
                self.last_warning
                or "No matching embeddings available."
            ) + " Showing keyword results."

            return self.keyword(
                query, limit, **filters
            )

        if not semantic:
            self.last_warning = (
                self.last_warning
                or "Semantic index unavailable or empty."
            ) + " Showing keyword results."

            return lexical[:limit]

        # Reciprocal rank fusion.
        # BM25 and cosine have different score scales.
        # Combine their ranks rather than raw scores.

        fused = {}

        for results in (lexical, semantic):
            for rank, result in enumerate(results, 1):
                uid = result["uid"]

                if uid not in fused:
                    fused[uid] = dict(result)
                    fused[uid]["score"] = 0.0

                fused[uid]["score"] += 1 / (60 + rank)

        return sorted(
            fused.values(),
            key=lambda result: result["score"],
            reverse=True
        )[:limit]

    def statistics(self):
        return {
            "documents": self.db.execute(
                "SELECT COUNT(*) FROM documents"
            ).fetchone()[0],

            "embedded_documents": self.db.execute("""
                SELECT COUNT(DISTINCT uid)
                FROM embeddings
                WHERE signature=?
            """, (
                self.provider.config.signature,
            )).fetchone()[0],

            "pending_embeddings":
                self.pending_embeddings()
        }

    def close(self):
        self.db.close()


def acorn_documents(database, tasks, folders=None):
    """Convert Acorn content into reusable search documents."""

    projects = {
        row["id"]: row["name"]
        for row in database.execute(
            "SELECT id, name FROM folders"
        )
    }

    documents = []

    for ident, name in projects.items():
        documents.append(SearchDocument(
            uid=f"project:{ident}",
            kind="project",
            title=name,
            project=name,
            reference=str(ident)
        ))

    for row in database.execute("""
        SELECT id, title, body, folder_id, trashed
        FROM tickets
    """):
        documents.append(SearchDocument(
            uid=f"ticket:{row['id']}",
            kind="ticket",
            title=row["title"] or "Untitled",
            body=row["body"] or "",
            project=projects.get(
                row["folder_id"], "Unsorted"
            ),
            status=(
                "resolved" if row["trashed"] else "open"
            ),
            reference=str(row["id"])
        ))

    categories = set()

    for task in tasks:
        category = task.get("category") or ""

        project = projects.get(
            task.get("project_id"),
            category or "Inbox"
        )

        documents.append(SearchDocument(
            uid=f"task:{task['id']}",
            kind="task",
            title=task["text"],
            project=project,
            status=(
                "completed" if task["done"] else "open"
            ),
            reference=task["id"]
        ))

        if category and task.get("project_id") is None:
            categories.add(category)

    if folders is not None:
        for category in folders.names():
            if folders.project_id(category) is None:
                categories.add(category)

    for category in sorted(categories):
        documents.append(SearchDocument(
            uid=f"category:{category}",
            kind="folder",
            title=category,
            project=category,
            reference=category
        ))

    return documents
