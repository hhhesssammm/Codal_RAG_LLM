from dataclasses import replace
from time import sleep
import pytest
from codal_rag.experiments.registry import Settings, REGISTRY
from codal_rag.extraction.tokens import Estimate
from codal_rag.pipelines.trial import trial
from codal_rag.documents.canonical import build
from tests.unit.test_documents import META


class Index:
    settings = Settings(smoke=True, top_k=2)
    documents = [build(META, [(1, "alpha\n\nnoise\n\nbeta")])]

    def search(self, query, m, **kwargs):
        def hit(index, rank):
            b = self.documents[0]["blocks"][index]
            return dict(
                rank=rank,
                chunk=dict(
                    chunk_id=b["text"],
                    text=b["text"],
                    document_id="d",
                    year="1403",
                    company=META["company"],
                    financial_period=META["financial_period"],
                    heading_path=[],
                    source_spans=[
                        dict(block_id=b["block_id"], start=0, end=len(b["text"]))
                    ],
                ),
            )

        return ([hit(0, 1), hit(1, 2)] if query == "q" else [hit(2, 1), hit(0, 2)]), {}


def atom(name):
    return dict(
        claim_id=name,
        claim_text=name,
        inference_level="explicit",
        conceptual_labels=[],
        evidence_ids=[name],
        attribution="reported_fact",
        basis=name,
        limitations="",
    )


class Service:
    def generate_json(self, system, user):
        import json

        request = json.loads(user)
        if "candidates" not in request:
            found = [e["id"] for e in request["evidence"] if e["id"] != "noise"]
            return dict(
                answer=" ".join(found),
                status="answerable" if len(found) == 2 else "partially_answerable",
                claims=[atom(s) for s in found],
            )
        candidates = request["candidates"]["explicit"]
        complete = len(candidates) == 2
        return dict(
            question_status="sufficient" if complete else "partially_sufficient",
            missing_evidence_requirements=[]
            if complete
            else [
                dict(description="test", query="next", category="missing_complementary")
            ],
            contradiction_information=[],
            justification="test",
            claims=[
                dict(
                    level="explicit",
                    index=i,
                    status="sufficient",
                    addresses_question=True,
                    coherent_unit=True,
                    individual_sufficient=True,
                    units=[
                        dict(
                            evidence_id=c["claim_id"],
                            quote=c["claim_text"],
                            role="test",
                        )
                    ],
                    joint_support="",
                    justification="",
                    missing_evidence_requirements=[],
                    contradiction_information=[],
                    calculations=[],
                )
                for i, c in enumerate(candidates)
            ],
        )


def run(arm="E3", client=None, **cfg):
    idx = Index()
    idx.settings = replace(idx.settings, **cfg)
    return trial(
        dict(question_text="q", question_id="1"),
        REGISTRY[arm],
        idx,
        client or Service(),
        Service(),
        Estimate(),
    )


def test_gap_and_repacking():
    assert run("E1")["response"]["status"] == "partially_answerable"
    result = run()
    assert result["response"]["status"] == "answerable", result
    assert result["iterations"][1]["dropped"][0]["chunk_id"] == "noise"
    assert result["operational"]["llm_calls"] == 4
    assert run(max_queries=0)["response"]["status"] == "partially_answerable"
    assert run(evidence_tokens=1)["stop"] == "context_budget"
    assert (
        run(cost_cap=0, input_price=1, output_price=1)["operational"]["llm_calls"] == 0
    )


@pytest.mark.parametrize("timeout", [False, True])
def test_failure_not_abstention(timeout):
    class Broken:
        def generate_json(self, *args):
            if timeout:
                sleep(1.2)
            raise RuntimeError("private")

    result = run(client=Broken(), timeout=1)
    assert result["response"]["status"] == "system_failure" and "private" not in str(
        result
    )
