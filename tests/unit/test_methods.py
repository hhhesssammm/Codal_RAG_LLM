from dataclasses import replace
import pytest
from codal_rag.experiments.registry import PRIMARY, REGISTRY, Settings
from codal_rag.retrieval.thesis import Corpus
from codal_rag.retrieval.routing import analyze
from codal_rag.documents.canonical import build
from tests.unit.test_documents import META, TEXT


class Stub:
    calls = 0

    def score(self, q, texts):
        assert len(texts) <= 30
        return list(range(len(texts)))

    def generate_json(self, *args):
        self.calls += 1
        return dict(
            topics=["secret_tag"], entities=[], questions=[], implicit_relations=[]
        )


def test_matrix_and_scope(tmp_path):
    cfg = Settings(smoke=True, chunk_tokens=22, metadata_reserve=6, overlap=2)
    src = build(
        dict(META, company="الف", symbol="سهم"), [(1, TEXT + "\n\n" + "نمونه " * 500)]
    )
    other = build(
        dict(META, document_id="doc2", company="ب", company_id="two"), [(1, TEXT)]
    )
    stub = Stub()
    corpus = Corpus([src, other], cfg, tmp_path, client=stub, reranker=stub)
    for key in PRIMARY:
        hits, trace = corpus.search("سهم ۱۴۰۳", REGISTRY[key])
        assert hits and "secret_tag" not in str(hits)
        if key in ("B3", "B4"):
            assert trace["rerank_pairs"] == 30 and hits[0]["pre_rank"] == 30
        if key == "B4":
            assert trace["predicted_scope"]["document_ids"] == ["d"]
    p2 = corpus.prepare(REGISTRY["P2"])[0].metadata
    a1 = corpus.prepare(REGISTRY["A1"])[0].metadata
    assert [(c["chunk_id"], c["text"], c["source_spans"]) for c in p2.values()] == [
        (c["chunk_id"], c["text"], c["source_spans"]) for c in a1.values()
    ]
    assert p2["0"]["embedding_text"] != a1["0"]["embedding_text"]
    calls = stub.calls
    Corpus([src, other], cfg, tmp_path, client=stub).prepare(REGISTRY["B5"])
    assert calls and calls == stub.calls
    assert analyze("نامشخص", corpus.catalog)["policy"] == "allowed_fallback"
    assert analyze("سهم ۱۴۰۳ و سال قبل", corpus.catalog)["policy"] == "allowed_fallback"
    assert len(analyze("سهم ۱۴۰۳/۰۱/۰۱", corpus.catalog)["dates"]) == 1
    assert not replace(cfg, embedding="BAAI/bge-m3").profile()["passage_prefix"]


def test_table_headers(tmp_path):
    cfg = Settings(smoke=True, chunk_tokens=22, metadata_reserve=6, overlap=1)
    doc = build(META, [(1, TEXT + "\n" + ("\n".join("| x | y |" for _ in range(10))))])
    corpus = Corpus([doc], cfg, tmp_path)
    corpus.prepare(REGISTRY["P2"])
    tables = [c for c in corpus.boundaries["structure"] if "|" in c["text"]]
    assert len(tables) > 1 and all("عنوان" in c["text"] for c in tables)
    assert sum(c["text"].count("x") for c in tables) == 10
    with pytest.raises(ValueError, match="Wide"):
        Corpus(
            [build(META, [(1, TEXT.replace("تست", " ".join([" a"] * 30)))])],
            cfg,
            tmp_path,
        ).prepare(REGISTRY["P2"])
