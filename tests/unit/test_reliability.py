import json
from copy import deepcopy
import pytest
from codal_rag.benchmark.store import Studio
from codal_rag.benchmark.reliability import Panel
from codal_rag.evaluation.judging import alpha, paired, blind
from codal_rag.financial.taxonomy import TAXONOMY
from tests.unit.test_studio import sample
from codal_rag.documents.canonical import span


def test_nominal_coincidence():
    assert alpha([dict(a="A", b="B")] * 2)["alpha"] == -0.5
    assert alpha([dict(a=0, b=0), dict(a=1, b=1)])["alpha"] == 1
    assert alpha([dict(a=1, b=1)])["status"] == "zero_expected_disagreement"
    assert alpha([dict(a=1, b=1)])["alpha"] is None
    r = alpha([{"a": 1, "b": None}, {"a": 0, "b": 1, "c": 1}, {"a": 1, "b": 0}])
    assert (r["n_units"], r["n_ratings"], r["n_raters"], r["missing"]) == (2, 5, 3, 1)
    assert r["alpha"] == pytest.approx(-1 / 3)
    with pytest.raises(ValueError):
        alpha([[("one", 1), ("one", 0)]])


def test_panel_blind_pre_adjudication(tmp_path):
    panel = Panel(Studio(tmp_path / "db"))
    _, q = sample()
    label = next(iter(TAXONOMY))
    panel.plan("p", [(q, "c"), (dict(q, question_id="b"), "c")], ["one", "two"])
    first = panel.assignment("p", "one")
    for unit in first:
        panel.vote("p", unit, "one", level="explicit", labels=[label], human=True)
    assert panel.assignment("p", "two") == first and "explicit" not in str(first)
    with pytest.raises(ValueError):
        panel.archive("p")
    assert panel.agreement("p")["inference_level"]["missing"] == 2
    for unit in first:
        panel.vote("p", unit, "two", level="implicit", labels=[], human=True)
    with pytest.raises(ValueError, match="Duplicate"):
        panel.vote("p", unit, "one", level="implicit", labels=[], human=True)
    raw = panel.agreement("p")
    assert raw["labels"][label]["alpha"] == raw["inference_level"]["alpha"] == -0.5
    panel.adjudicate(
        "p",
        "operator",
        {k: dict(level="explicit", labels=[]) for k in first},
        "synthetic",
    )
    assert panel.archive("p")["resolution"]["agreement"] == raw
    assert panel.archive("p")["votes"][unit]["two"]["level"] == "implicit"
    with pytest.raises(ValueError, match="Closed"):
        panel.vote("p", unit, "one", level="latent", labels=[], human=True)


def test_source_and_order():
    doc, q = sample()
    b = doc["blocks"][-1]
    cell = span(doc, b, row_id="r2", column_id="c1")
    chunk = dict(chunk_id="i", text=cell["text"], source_spans=[cell], document_id="d")
    a = dict(
        method="P2",
        context=[dict(chunk=chunk)],
        response=dict(
            claims=[
                dict(claim_text="first", inference_level="explicit", evidence_ids=["i"])
            ]
        ),
    )
    entry = blind(
        q, a["response"], a["context"], a["response"]["claims"][0], {"d": doc}
    )
    source = entry["cited_evidence"][0]
    assert source["document"]["company"] and source["document"]["financial_period"]
    loc = source["locations"][0]
    assert (
        loc["text"] == "(۲)"
        and loc["page_number"] == 1
        and loc["heading_path"] == ["الف", "ب"]
    )
    assert (loc["table_id"], loc["row_id"], loc["column_id"]) == (
        b["table_id"],
        "r2",
        "c1",
    )
    other = deepcopy(a)
    other["method"] = "B2"
    other["response"]["claims"][0]["claim_text"] = "second"
    seen = []

    class Judge:
        model = "test"
        revision = "synthetic"

        def generate_json(self, system, user):
            assert "P2" not in user and "B2" not in user and "method" not in user
            seen.append(json.loads(user)[0][0]["claim"]["claim_text"])
            return dict(winner="first", reason="synthetic")

    r = paired(q, a, other, Judge())
    assert (
        seen == ["first", "second"]
        and r["order_sensitive"]
        and r["prompt"]
        and r["revision"] == "synthetic"
    )
    for bad in (None, {}, {"winner": "first"}, {"winner": "x", "reason": "x"}):
        judge = Judge()
        judge.generate_json = lambda *_: bad
        with pytest.raises(ValueError):
            paired(q, a, other, judge)


def test_packets_reject_changed_coordinates(tmp_path, smoke_config):
    from codal_rag.evaluation.packets import packets, reconcile
    from tests.integration.test_thesis import (
        snapshot,
        execute,
        Settings,
        Fixture,
        Estimate,
        load_json,
    )

    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    root = execute(
        data,
        smoke_config,
        Settings(smoke=True),
        ["A1"],
        tmp_path / "run",
        generator=Fixture(),
        counter=Estimate(),
    )
    file = packets(data, root, tmp_path / "packets")
    items, key = load_json(file), load_json(file.with_name("private-key.json"))
    data = items[0]["claims"]["a"]["input"]["cited_evidence"][0]
    assert data["locations"][0]["heading_path"] == ["الف", "ب"]
    items[0]["reviewer_id"] = "fixture"
    data["locations"][0]["start"] += 1
    with pytest.raises(ValueError, match="obsolete"):
        reconcile(key, items)
