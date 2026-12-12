"""The E arms consume only user constraints and the authorized split catalog."""

from dataclasses import replace
import json
import pytest
from codal_rag.benchmark.schema import snapshot
from codal_rag.experiments.manager import execute
from codal_rag.experiments.registry import PRIMARY, REGISTRY, Settings
from codal_rag.experiments.report import evaluate
from codal_rag.pipelines.trial import trial
from codal_rag.retrieval.scope import egar_scope
from codal_rag.storage.json_io import load_json
from tests.integration.test_adaptive_v3 import Service, Index, Estimate, run
from tests.integration.test_thesis import Fixture, sample
from tests.unit.test_documents import META, build


def test_all_arms_and_verifiers():
    assert len(PRIMARY) == 9
    for name in ("E0", "E1", "E2", "E3"):
        record = run(name)
        assert not record.get("error_type")
        assert record["response"]["status"] != "system_failure"
        assert record["effective_scope"]["document_ids"] == ["d"]
        if name != "E0":
            assert record["verifier"]["shared"] and record["verifier"]["prompt_hash"]
            assert record["operational"]["verification_calls"] >= 1
        if name in ("E2", "E3"):
            assert record["iterations"][0]["new_evidence"] == ["beta"]
            assert record["candidate_count"] == 4
    other = run("E3", verifier="fixture-independent", verifier_revision="r2")
    assert not other["verifier"]["shared"] and other["verifier"]["revision"] == "r2"
    assert other["operational"]["verification_cost"] is None
    with pytest.raises(ValueError):
        Settings(verifier="missing-revision")


def test_locked_scope_and_no_unrequested_company():
    docs = [
        build(dict(META, company="الف", symbol="فالف", aliases=["اول"]), [(1, "a")]),
        build(
            dict(META, document_id="e", company_id="another", company="ب", symbol="فب"),
            [(1, "b")],
        ),
    ]
    scope, _ = egar_scope("اول ۱۴۰۳", docs)
    assert scope.document_ids == ("d",)
    assert egar_scope("فب", docs, locked=scope)[0] is None
    assert egar_scope("فروش", docs)[0] is None
    assert egar_scope("اول", docs, {"document_ids": ["e"]})[0] is None
    assert egar_scope("فالف ۱۴۰۲", docs)[0] is None
    assert egar_scope("فالف", docs, {"companies": ["الف"]})[0] == scope
    docs[1]["metadata"]["split"] = "test"
    with pytest.raises(ValueError):
        egar_scope("فالف", docs)


@pytest.mark.parametrize(
    "violation", ["year", "outside", "settings", "budget", "repeat", "query"]
)
def test_supplement_boundary(violation):
    scopes = []

    class Changing(Index):
        def search(self, query, m, **kwargs):
            scopes.append(kwargs["user_scope"])
            hits, info = super().search(query, m, **kwargs)
            if query != "q":
                if violation == "year":
                    hits[0]["chunk"]["year"] = "1401"
                if violation == "outside":
                    hits[0]["chunk"]["document_id"] = "outside"
                if violation == "settings":
                    self.settings = replace(self.settings, top_k=3)
                if violation == "budget":
                    hits *= 2
                if violation == "repeat":
                    hits = [hits[1]]
            return hits, info

    class Reviewer(Service):
        def generate_json(self, system, user):
            data = json.loads(user)
            assert data["scope"]["document_ids"] == ["d"]
            reply = super().generate_json(system, user)
            if violation == "query":
                gap = reply["missing_evidence_requirements"][0]
                reply["missing_evidence_requirements"] = [
                    dict(gap, query="۱۴۰۱"),
                    dict(gap, query="q"),
                ]
            return reply

    result = trial(
        {"question_id": "fixture", "question_text": "q"},
        REGISTRY["E2"],
        Changing(),
        Service(),
        Reviewer(),
        Estimate(),
        user_scope={"years": ["1403"]},
    )
    assert all(s == scopes[0] for s in scopes) and scopes[0]["document_ids"] == ["d"]
    if violation in {"repeat", "query"}:
        assert result["stop"] == "no_new_evidence_or_query_limit"
        assert len(scopes) == (1 if violation == "query" else 2)
        assert result["iterations"][0]["new_evidence"] == []
    else:
        assert result["response"]["status"] == "system_failure"


def test_egar_batch_blind_explicit_scopes(tmp_path, smoke_config):
    doc, q = sample()
    other = build(
        dict(
            META,
            document_id="other",
            company_id="other",
            company="other",
            symbol="second",
        ),
        [(1, "نامرتبط")],
    )
    data = snapshot(
        [doc, other], [dict(q, reference_answer="PRIVATE_GOLD")], "fixture", "fixture"
    )

    def start(name, scopes):
        return execute(
            data,
            smoke_config,
            Settings(smoke=True),
            ["E0", "E1", "E2", "E3"],
            tmp_path / name,
            generator=Fixture(),
            verifier=Service(),
            counter=Estimate(),
            user_scopes=scopes,
        )

    ambiguous = start("ambiguous", None)
    assert all(
        load_json(p)["stop"] == "ambiguous_scope"
        for p in (ambiguous / "raw").glob("*.json")
    )
    root = start("explicit", {"q": {"document_ids": ["d"]}})
    assert len(evaluate(data, root, resamples=5)["paired"]) == 6
    for file in (root / "raw").glob("*.json"):
        record = load_json(file)
        assert record["response"]["status"] != "system_failure"
        assert record["effective_scope"]["document_ids"] == ["d"]
        assert record["ranking"] and all(
            h["chunk"]["document_id"] == "d" for h in record["ranking"]
        )
        assert "PRIVATE_GOLD" not in str(record)


def test_index_replacement_and_accounted_verifier_usage():
    class Indexed(Index):
        def __init__(self):
            self.indexes = {}
            self.preparation = {}

        def search(self, query, m, **kwargs):
            key = (m.boundary, m.metadata, m.heading)
            self.indexes[key] = object()
            self.preparation["/".join(map(str, key))] = dict(
                representation_hash="fixture", count=3
            )
            return super().search(query, m, **kwargs)

    record = trial(
        dict(question_text="q", question_id="1"),
        REGISTRY["E2"],
        Indexed(),
        Service(),
        Service(),
        Estimate(),
    )
    assert record["response"]["status"] == "system_failure" and record["index_hash"]
    index = Index()
    index.settings = replace(index.settings, input_price=1, output_price=2)
    service = Service()
    service.last_usage = dict(prompt_tokens=10, completion_tokens=5)
    record = trial(
        dict(question_text="q", question_id="1"),
        REGISTRY["E2"],
        index,
        service,
        service,
        Estimate(),
    )
    assert record["operational"]["verification_cost"] == pytest.approx(40 / 1e6)
    assert record["verifier"]["mode"] == "shared"
