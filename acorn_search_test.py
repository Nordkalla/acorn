"""Synthetic tests; does not index personal notebook data."""

import tempfile
from pathlib import Path

from acorn_embeddings import (
    EmbeddingProvider,
    EmbeddingError
)

from acorn_search import (
    ForageIndex,
    SearchDocument,
    stand_out
)

provider = EmbeddingProvider()

documents = [
    SearchDocument(
        uid="ticket:1",
        kind="ticket",
        title="Tileable texture generation",
        body=(
            "Create seamless repeating block textures "
            "using ComfyUI and edge matching."
        ),
        project="Cottage Magic",
        status="open"
    ),
    SearchDocument(
        uid="ticket:2",
        kind="ticket",
        title="Portable application packaging",
        body=(
            "Package PySide6 applications as "
            "standalone macOS and Windows executables."
        ),
        project="Acorn",
        status="open"
    ),
    SearchDocument(
        uid="task:1",
        kind="task",
        title="Remove image backgrounds",
        body=(
            "Preserve white flower petals while "
            "removing a white background."
        ),
        project="Sprite Foundry",
        status="open"
    ),
    SearchDocument(
        uid="ticket:3",
        kind="ticket",
        title="Always-on utility server",
        body=(
            "Configure a lightweight Debian machine "
            "with Tailscale and Wake-on-LAN."
        ),
        project="Warren",
        status="resolved"
    )
]

with tempfile.TemporaryDirectory() as directory:
    index = ForageIndex(
        Path(directory) / "test.db",
        provider
    )

    try:
        stats = index.synchronize(documents)

        assert stats["documents"] == 4
        assert stats["changed"] == 4

        print("PASS: Initial indexing")

        stats = index.synchronize(documents)
        assert stats["changed"] == 0

        print("PASS: Incremental indexing")

        results = index.search(
            "seamless textures",
            mode="keyword"
        )

        assert results[0]["uid"] == "ticket:1"

        print("PASS: FTS5 keyword ranking")

        results = index.search(
            "server",
            mode="keyword",
            status="open"
        )

        assert not results

        print("PASS: Status filtering")

        print("\n=== EMBEDDING PROVIDER ===")

        try:
            print(provider.probe())

            stats = index.index_embeddings(
                progress=lambda done, total:
                    print(f"Embedded {done}/{total}")
            )

            assert stats["embedded"] == 4

            print("PASS: Embedding indexing")

            stats = index.index_embeddings()
            assert stats["embedded"] == 0

            print("PASS: Embedding cache reuse")

            for mode in ("semantic", "hybrid"):
                print(f"\n=== {mode.upper()} SEARCH ===")

                results = index.search(
                    "making images repeat without visible borders",
                    mode=mode
                )

                for result in results:
                    print(
                        f"{result['score']:.4f}",
                        result["title"]
                    )

                if results[0]["uid"] == "ticket:1":
                    print("PASS: Expected top result")
                else:
                    print(
                        "REVIEW: Unexpected semantic ranking"
                    )

        except EmbeddingError as exc:
            print("Embedding service unavailable:", exc)
            print("Keyword search remains functional.")

        stats = index.synchronize(documents[:-1])
        assert stats["removed"] == 1

        print("\nPASS: Deleted document cleanup")
        print(index.statistics())

    finally:
        index.close()

# Relevance filtering: deterministic, no embedding service needed.

background = [
    {"uid": f"noise:{n}", "score": 0.44 + (n % 7) * 0.015}
    for n in range(30)
]
strong = {"uid": "match", "score": 0.72}
close = {"uid": "close", "score": 0.66}

kept = {r["uid"] for r in stand_out(background + [strong, close])}
assert kept == {"match", "close"}, kept
print("PASS: Only matches that stand out from the background survive")

kept = {r["uid"] for r in stand_out(background)}
assert len(kept) <= 3, kept
print("PASS: A query with no real match returns little or nothing")

few = [{"uid": "a", "score": 0.52}, {"uid": "b", "score": 0.61}]
assert [r["uid"] for r in stand_out(few)] == ["b"]
print("PASS: Small collections use a stricter floor")

assert stand_out([]) == []

with tempfile.TemporaryDirectory() as folder:
    words = ForageIndex(
        Path(folder) / "keyword.db", provider=provider
    )

    try:
        words.synchronize([
            SearchDocument(uid="a", kind="ticket",
                           title="Tooltip polish",
                           body="Today the tooltip moves."),
            SearchDocument(uid="b", kind="ticket",
                           title="Server backups",
                           body="Back up the server nightly."),
        ])

        found = {r["uid"] for r in words.keyword(
            "how to back up my server"
        )}
        assert found == {"b"}, found
        print("PASS: Common words no longer match everything")

        # Only common words: fall back to matching them literally,
        # whole words only ("to" must not match "tooltip").
        found = {r["uid"] for r in words.keyword("to")}
        assert found == set(), found

        found = {r["uid"] for r in words.keyword("the")}
        assert found == {"a", "b"}, found
        print("PASS: Queries of only common words match whole words")

    finally:
        words.close()

print("\nForage backend smoke tests finished.")
