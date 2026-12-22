"""Split-local FAISS indexes. Reuse boundary snapshots across representations."""

from time import perf_counter
from typing import Protocol
import math
from codal_rag.chunking.mapped import chunks, Offsets
from codal_rag.indexing.metadata import represent
from codal_rag.indexing.embeddings import EmbeddingModel, HashEmbeddingModel
from codal_rag.indexing.faiss_store import FaissVectorStore
from codal_rag.retrieval.sparse import BM25, reciprocal_rank_fusion
from codal_rag.retrieval.routing import analyze
from codal_rag.retrieval.scope import canonical, RetrievalScope
from codal_rag.storage.json_io import digest


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoder:
    def __init__(self, settings):
        from sentence_transformers import CrossEncoder as Model
        import re

        if settings.trust_reviewed_reranker_code and not re.fullmatch(
            "[0-9a-f]{40}", settings.reranker_revision
        ):
            raise ValueError("Reviewed remote code requires an immutable revision")
        self.model = Model(
            settings.reranker,
            device=settings.device,
            revision=settings.reranker_revision or None,
            trust_remote_code=settings.trust_reviewed_reranker_code,
        )

    def score(self, query, texts):
        return [float(v) for v in self.model.predict([(query, t) for t in texts])]


def encoder(settings):
    if settings.smoke:
        return HashEmbeddingModel(), Offsets()
    from sentence_transformers import SentenceTransformer

    p = settings.profile()
    model = SentenceTransformer(
        p["model"], device=p["device"], revision=p["revision"] or None
    )
    if not model.tokenizer.is_fast:
        raise ValueError("Source offsets require a fast tokenizer")
    return EmbeddingModel(
        p["model"],
        query_prefix=p["query_prefix"],
        passage_prefix=p["passage_prefix"],
        revision=p["revision"],
        model=model,
    ), Offsets(model.tokenizer)


class Corpus:
    def __init__(self, documents, settings, cache, *, client=None, reranker=None):
        # A split name alone (e.g. validation) is not a corpus identity.
        namespaces = {
            tuple(
                d["metadata"].get(k)
                for k in (
                    "dataset",
                    "benchmark",
                    "dataset_revision",
                    "track",
                    "corpus",
                    "split",
                )
            )
            for d in documents
        }
        if len(namespaces) > 1:
            raise ValueError("Mixed retrieval namespaces or splits")
        self.integrated_track = None
        if documents:
            meta = documents[0]["metadata"]
            if (
                meta.get("benchmark") in {"financebench", "finlfqa"}
                and meta.get("dataset") != meta["benchmark"]
            ):
                raise ValueError("Unregistered external document")
            if meta.get("track") or meta.get("dataset"):
                from codal_rag.benchmark.integration import (
                    FIXTURE_VERSION,
                    Selection,
                    THESIS,
                    SHARED,
                    DERIVED,
                )

                selection = Selection(
                    meta.get("dataset"),
                    meta.get("track"),
                    meta.get("split"),
                    meta.get("corpus", "none"),
                )
                if selection.track not in (THESIS, SHARED, DERIVED):
                    raise ValueError("This condition cannot populate a retrieval index")
                if (
                    selection.split == "test"
                    or not settings.smoke
                    or meta.get("dataset_revision") != FIXTURE_VERSION
                ):
                    raise ValueError(
                        "Integrated indexes require a synthetic development fixture"
                    )
                self.integrated_track = selection.track
        self.documents = documents
        self.catalog = [
            {
                k: m[k]
                for k in (
                    "document_id",
                    "company_id",
                    "company",
                    "symbol",
                    "financial_year",
                    "financial_period",
                    "aliases",
                )
                if k in m
            }
            for m in (d["metadata"] for d in documents)
        ]
        if len({d["metadata"]["split"] for d in documents}) != 1:
            raise ValueError("One split per index")
        self.settings = settings
        self.cache = cache
        self.client = client
        self.model, self.offsets = encoder(settings)
        self.reranker = reranker
        self.boundaries = {}
        self.indexes = {}
        self.preparation = {}

    def prepare(self, m):
        if self.integrated_track:
            from codal_rag.benchmark.integration import missing_features

            reason = missing_features(self.documents, self.integrated_track, m)
            if reason:
                raise ValueError("Method unavailable: " + reason)
            if (m.rerank and self.reranker is None) or (
                m.metadata == "semantic" and self.client is None
            ):
                raise ValueError("Integrated fixtures require offline doubles")
        key = (m.boundary, m.metadata, m.heading)
        if key in self.indexes:
            return self.indexes[key]
        start = perf_counter()
        if m.boundary not in self.boundaries:
            self.boundaries[m.boundary] = [
                c
                for doc in self.documents
                for c in chunks(doc, m.boundary, self.settings, self.offsets)
            ]
        source = self.boundaries[m.boundary]
        if not source:
            raise ValueError("No searchable blocks")
        records = []
        calls = 0
        usage = []
        for c in source:
            text, called = represent(
                c, m, self.settings, self.offsets, self.client, self.cache
            )
            calls += int(called)
            if called:
                usage.append(getattr(self.client, "last_usage", None) or {})
            records.append(dict(c, embedding_text=text))
        embed = perf_counter()
        vectors = self.model.encode_passages([r["embedding_text"] for r in records])
        elapsed = perf_counter() - embed
        store = FaissVectorStore(self.model.dimension)
        store.add(vectors, records)
        self.indexes[key] = (store, BM25(store.metadata))
        tokens = {
            k: sum(u[k] for u in usage)
            if all(type(u.get(k)) is int for u in usage)
            else None
            for k in ("prompt_tokens", "completion_tokens")
        }
        cost = None
        if None not in (
            *tokens.values(),
            self.settings.input_price,
            self.settings.output_price,
        ):
            cost = (
                tokens["prompt_tokens"] * self.settings.input_price
                + tokens["completion_tokens"] * self.settings.output_price
            ) / 1e6
        self.preparation["/".join(map(str, key))] = dict(
            metadata_usage=tokens,
            metadata_cost=cost,
            indexing_seconds=perf_counter() - start,
            embedding_seconds=elapsed,
            metadata_calls=calls,
            representation_hash=digest([r["embedding_text"] for r in records]),
            count=len(records),
        )
        return self.indexes[key]

    def search(self, question, m, *, user_scope=None, limit=None):
        store, sparse = self.prepare(m)
        start = perf_counter()
        cfg = self.settings
        user = RetrievalScope(**(user_scope or {}))
        catalog = [
            d for d in self.catalog if user.matches(dict(d, year=d["financial_year"]))
        ]
        if not catalog or set(user.document_ids) - {c["document_id"] for c in catalog}:
            raise ValueError("Empty or forbidden user scope")
        route = analyze(question, catalog) if m.route else None
        docs = (
            set(route["document_ids"]) if route else {d["document_id"] for d in catalog}
        )
        allowed = {i for i, c in store.metadata.items() if c["document_id"] in docs}
        depth = min(cfg.candidate_k, 30) if m.rerank else cfg.candidate_k
        q = canonical(question)
        vector = self.model.encode_query(q)
        dense = store.search(vector, depth, allowed_ids=allowed)
        hits = dense
        if m.retrieval == "hybrid":
            hits = reciprocal_rank_fusion(
                {"dense": dense, "bm25": sparse.search(q, depth, allowed)},
                depth,
                cfg.rrf_k,
            )
        trace = dict(
            allowed_corpus=[c["document_id"] for c in self.catalog],
            user_scope=user.to_dict(),
            predicted_scope=route,
            retrieval_seconds=perf_counter() - start,
            reranking_seconds=0.0,
            rerank_pairs=0,
        )
        if m.rerank and hits:
            now = perf_counter()
            if self.reranker is None:
                self.reranker = CrossEncoder(cfg)
            scores = self.reranker.score(
                question, [h["chunk"]["embedding_text"] for h in hits]
            )
            if len(scores) != len(hits) or not all(math.isfinite(x) for x in scores):
                raise ValueError("Invalid reranker response")
            hits = sorted(
                [
                    dict(h, pre_rank=h["rank"], rerank_score=float(x))
                    for h, x in zip(hits, scores)
                ],
                key=lambda h: -h["rerank_score"],
            )
            hits = [dict(h, rank=i) for i, h in enumerate(hits, 1)]
            trace.update(
                rerank_pairs=len(hits),
                reranking_seconds=perf_counter() - now,
                ranks=[
                    (h["chunk"]["chunk_id"], h["pre_rank"], h["rank"]) for h in hits
                ],
            )
        clean = []
        for h in hits[: limit or max(10, cfg.top_k)]:
            c = {k: v for k, v in h["chunk"].items() if k != "embedding_text"}
            if not m.heading:
                c["heading_path"] = []
            clean.append(dict(h, chunk=c))
        return clean, trace
