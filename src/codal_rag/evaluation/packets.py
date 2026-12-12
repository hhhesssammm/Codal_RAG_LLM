"""Blind human adjudication by random assignment IDs. Keep the key with the operator."""

from pathlib import Path
from secrets import SystemRandom
from uuid import uuid4

from codal_rag.benchmark.schema import validate
from codal_rag.evaluation.judging import blind
from codal_rag.experiments.manager import read_record
from codal_rag.storage.json_io import load_json, save_json, digest


def packets(data, root, output):
    validate(data)
    root, output = Path(root), Path(output)
    run = load_json(root / "run.json")
    if (
        run["state"] != "complete"
        or data["dataset_hash"] != run["spec"]["dataset_hash"]
    ):
        raise ValueError("Wrong or incomplete run")
    questions = {q["question_id"]: q for q in data["questions"]}
    docs = {d["metadata"]["document_id"]: d for d in data["documents"]}
    private = {}
    items = []
    for task, info in run["tasks"].items():
        record = read_record(root, info)
        q = questions[info["qid"]]
        if not record.get("response", {}).get("claims"):
            continue
        uid = uuid4().hex
        private[uid] = dict(task=task, artifact_hash=info["sha"])
        entries = {}
        for c in record["response"]["claims"]:
            entries[c["claim_id"]] = dict(
                input=blind(q, record["response"], record["context"], c, docs),
                decision=dict(
                    gold_claim_id=None,
                    semantic_correct=None,
                    evidence_support=None,
                    citation_correct=None,
                    complementary=None,
                    numerical_correct=None,
                    reason="",
                ),
            )
        private[uid].update(
            version=2, inputs=digest({k: v["input"] for k, v in entries.items()})
        )
        items.append(dict(version=2, assignment=uid, reviewer_id="", claims=entries))
    SystemRandom().shuffle(items)
    output.mkdir(parents=True, exist_ok=False)
    save_json(private, output / "private-key.json")
    return save_json(items, output / "review.json")


def reconcile(key, items):
    if len(items) != len(key) or {i["assignment"] for i in items} != set(key):
        raise ValueError("Incomplete review batch")
    decisions = {}
    for item in items:
        entry = key[item["assignment"]]
        if (
            entry.get("version") != 2
            or item.get("version") != 2
            or entry["inputs"]
            != digest({k: v["input"] for k, v in item["claims"].items()})
        ):
            raise ValueError("Unverified or obsolete review packet")
        if not item["reviewer_id"].strip():
            raise ValueError("Reviewer ID required")
        decisions[entry["task"]] = dict(
            artifact_hash=entry["artifact_hash"],
            reviewer_id=item["reviewer_id"],
            claims={cid: v["decision"] for cid, v in item["claims"].items()},
        )
    return decisions
