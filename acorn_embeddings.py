"""Configurable local embedding provider for Forage."""

import json
import math
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class EmbeddingConfig:
    endpoint: str = "http://127.0.0.1:1234/v1"
    model: str = "text-embedding-nomic-embed-text-v1.5"
    timeout: float = 30.0
    batch_size: int = 8
    document_prefix: str = "search_document: "
    query_prefix: str = "search_query: "

    @property
    def signature(self):
        return json.dumps({
            "endpoint": self.endpoint.rstrip("/"),
            "model": self.model,
            "document_prefix": self.document_prefix,
            "query_prefix": self.query_prefix,
            "format_version": 1
        }, sort_keys=True)


class EmbeddingError(RuntimeError):
    pass


def normalize(vector):
    values = [float(value) for value in vector]

    if not values or not all(
        math.isfinite(value) for value in values
    ):
        raise EmbeddingError("Invalid embedding vector")

    magnitude = math.sqrt(
        sum(value * value for value in values)
    )

    if not magnitude:
        raise EmbeddingError("Empty embedding magnitude")

    return [value / magnitude for value in values]


def cosine(a, b):
    if len(a) != len(b):
        return None

    return sum(x * y for x, y in zip(a, b))


class EmbeddingProvider:

    def __init__(self, config=None):
        self.config = config or EmbeddingConfig()

    def embed(self, texts, query=False):
        if not texts:
            return []

        prefix = (
            self.config.query_prefix
            if query
            else self.config.document_prefix
        )

        output = []

        for start in range(
            0, len(texts), self.config.batch_size
        ):
            batch = texts[
                start:start + self.config.batch_size
            ]

            payload = json.dumps({
                "model": self.config.model,
                "input": [
                    prefix + text for text in batch
                ]
            }).encode("utf-8")

            request = urllib.request.Request(
                self.config.endpoint.rstrip("/")
                + "/embeddings",
                data=payload,
                headers={
                    "Content-Type": "application/json"
                },
                method="POST"
            )

            try:
                with urllib.request.urlopen(
                    request,
                    timeout=self.config.timeout
                ) as response:
                    result = json.load(response)

                entries = sorted(
                    result["data"],
                    key=lambda item: item["index"]
                )

                if len(entries) != len(batch):
                    raise EmbeddingError(
                        "Unexpected embedding count"
                    )

                output.extend(
                    normalize(item["embedding"])
                    for item in entries
                )

            except Exception as exc:
                raise EmbeddingError(str(exc)) from exc

        return output

    def probe(self):
        vector = self.embed(
            ["A small woodland search engine."],
            query=True
        )[0]

        return {
            "model": self.config.model,
            "dimensions": len(vector),
            "endpoint": self.config.endpoint
        }
