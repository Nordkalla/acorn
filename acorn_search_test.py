"""Synthetic tests; does not index personal notebook data."""

import tempfile
from pathlib import Path

from acorn_embeddings import (
    EmbeddingProvider,
    EmbeddingError
)

from acorn_search import (
    ForageIndex,
    SearchDocument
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

print("\nForage backend smoke tests finished.")
