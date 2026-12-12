from collections import defaultdict
import re
from codal_rag.documents.canonical import resolve
from codal_rag.financial.taxonomy import TAXONOMY, VERSION
from codal_rag.evaluation.benchmark import validate_full_protocol
from codal_rag.retrieval.scope import canonical
from codal_rag.storage.json_io import digest

TASKS = (
    "direct_extraction",
    "numerical_reasoning",
    "multi_section_reasoning",
    "conceptual_analysis",
)
LEVELS = ("explicit", "implicit", "latent")
STATES = ("draft", "reviewed", "adjudicated", "human_validated", "frozen")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")


def template():
    return dict(
        question_id="",
        question_text="",
        question_origin="manual",
        question_type="",
        task_type=TASKS[0],
        company_id="",
        industry="",
        split="development",
        answerability=True,
        reference_answer="",
        gold_claims=[],
        acceptable_answer_variants=[],
        gold_evidence_sets=[],
        alternative_evidence_sets=[],
        numerical_ground_truth=None,
        expected_calculation=None,
        expected_units=None,
        expected_financial_period=None,
        expected_conceptual_labels=[],
        annotation_status="draft",
        annotation_version=0,
        annotator_id="",
        reviewer_id="",
        review_notes="",
        disagreements=[],
        automatic_review=None,
        synthetic=False,
    )


def public(q):
    return {"question_id": q["question_id"], "question_text": q["question_text"]}


def validate_question(q, docs, *, schema_version=4, official=False):
    if (
        not ID.fullmatch(q["question_id"])
        or q["task_type"] not in TASKS
        or q["annotation_status"] not in STATES
    ):
        raise ValueError("Invalid question id, task or review state")
    if (
        type(q["answerability"]) is not bool
        or type(q["synthetic"]) is not bool
        or not all(
            isinstance(q.get(k), str) and q[k].strip()
            for k in (
                "question_text",
                "question_origin",
                "annotator_id",
                "question_type",
            )
        )
    ):
        raise ValueError("Incomplete question or unknown provenance")
    if not any(
        (d["metadata"]["company_id"], d["metadata"]["industry"], d["metadata"]["split"])
        == (q["company_id"], q["industry"], q["split"])
        for d in docs.values()
    ):
        raise ValueError("Question company, industry or split mismatch")
    if q["annotation_status"] in ("human_validated", "frozen") and (
        not isinstance(q.get("reviewer_id"), str)
        or not q["reviewer_id"].strip()
        or q["reviewer_id"].strip() == q["annotator_id"].strip()
        or q.get("human_review") is not True
    ):
        raise ValueError("Independent human review required")
    if official and schema_version >= 4:
        if type(q.get("annotation_version")) is not int or q["annotation_version"] < 1:
            raise ValueError("Missing official annotation revision")
        if q["question_origin"] == "llm_draft" and (
            not q.get("generator") or not q.get("prompt_hash")
        ):
            raise ValueError("Missing draft provenance")
    claims = q["gold_claims"]
    if not q["answerability"]:
        if (
            claims
            or q["reference_answer"]
            or q.get("gold_evidence_sets")
            or q.get("alternative_evidence_sets")
            or (schema_version >= 4 and q.get("numerical_ground_truth") is not None)
        ):
            raise ValueError("Control must have no reference answer or sufficient set")
        return
    if not claims or not q["reference_answer"].strip():
        raise ValueError("Reference and claims required")
    if (
        schema_version == 3
        and q["task_type"] == "numerical_reasoning"
        and any(
            q.get(k) in (None, "")
            for k in (
                "numerical_ground_truth",
                "expected_units",
                "expected_financial_period",
                "expected_calculation",
            )
        )
    ):
        raise ValueError("Numerical reference incomplete")
    ids = set()
    for c in claims:
        if (
            c["claim_id"] in ids
            or not ID.fullmatch(c["claim_id"])
            or not c["claim_text"].strip()
            or c["inference_level"] not in LEVELS
        ):
            raise ValueError("Invalid or duplicate gold claim")
        ids.add(c["claim_id"])
        if (
            not isinstance(c["conceptual_labels"], list)
            or len(set(c["conceptual_labels"])) != len(c["conceptual_labels"])
            or set(c["conceptual_labels"]) - TAXONOMY.keys()
            or not c["evidence_sets"]
        ):
            raise ValueError("Missing labels or supporting sets")
        for group in c["evidence_sets"]:
            if not group or len({s["evidence_id"] for s in group}) != len(group):
                raise ValueError("Empty or duplicate evidence")
            units = set()
            facts = set()
            for s in group:
                doc = docs.get(s["document_id"])
                if (
                    not doc
                    or doc["metadata"]["split"] != q["split"]
                    or doc["metadata"]["company_id"] != q["company_id"]
                ):
                    raise ValueError("Evidence company or split mismatch")
                resolve(doc, s)
                units.add((s["document_id"], s["block_id"]))
                facts.add(canonical(s["text"]))
            if c["inference_level"] == "latent" and (
                min(len(units), len(facts)) < 2 or not c.get("complementarity")
            ):
                raise ValueError(
                    "Latent claim requires complementary units and rationale"
                )
            if c["inference_level"] == "implicit" and len(units) != 1:
                raise ValueError("Implicit reference must use one content unit")
    if schema_version >= 4:
        from codal_rag.financial.policy import validate_reference

        numerical = q["task_type"] == "numerical_reasoning"
        flags = [
            validate_reference(c, docs, official=official, require_marker=numerical)
            for c in claims
        ]
        if numerical and not any(flags):
            raise ValueError("Numerical question requires claim-level references")
        if any(
            q.get(k) not in ("", None)
            for k in (
                "numerical_ground_truth",
                "expected_units",
                "expected_financial_period",
                "expected_calculation",
            )
        ):
            raise ValueError("Move numerical fields from question to individual claims")
    for group in q.get("gold_evidence_sets", []) + q.get(
        "alternative_evidence_sets", []
    ):
        evidence = {s["evidence_id"] for s in group}
        for s in group:
            resolve(docs[s["document_id"]], s)
            if docs[s["document_id"]]["metadata"]["company_id"] != q["company_id"]:
                raise ValueError("Question set crosses companies")
        if len(evidence) != len(group) or not all(
            any(
                {s["evidence_id"] for s in alt} <= evidence
                for alt in c["evidence_sets"]
            )
            for c in claims
        ):
            raise ValueError("Question set must cover every claim")


def validate(data):
    if (
        data["schema_version"] not in (3, 4)
        or data["mode"] not in ("custom", "proposal")
        or not data["dataset_version"]
        or not data["corpus_version"]
    ):
        raise ValueError("Invalid dataset version or protocol")
    docs = {}
    companies = defaultdict(set)
    for d in data["documents"]:
        m = d["metadata"]
        if m["document_id"] in docs or m["split"] not in ("development", "test"):
            raise ValueError("Duplicate document or invalid split")
        docs[m["document_id"]] = d
        companies[m["company_id"]].add((m["split"], m["industry"]))
    if not docs or any(len(parts) > 1 for parts in companies.values()):
        raise ValueError("Missing corpus or company split leakage")
    questions = data["questions"]
    if not questions or len({q["question_id"] for q in questions}) != len(questions):
        raise ValueError("Empty or duplicate questions")
    for q in questions:
        validate_question(
            q,
            docs,
            schema_version=data["schema_version"],
            official=data["mode"] == "proposal",
        )
        if q["synthetic"] != data["synthetic"]:
            raise ValueError("Mixed synthetic and real samples")
    if data.get("taxonomy_version") != VERSION or data.get("taxonomy_hash") != digest(
        TAXONOMY
    ):
        raise ValueError("Taxonomy version mismatch")
    if data["mode"] == "proposal":
        if len({d["metadata"]["source_hash"] for d in docs.values()}) != len(docs):
            raise ValueError("Repeated original in proposal corpus")
        if data["synthetic"] or any(
            q["annotation_status"] != "frozen" for q in questions
        ):
            raise ValueError(
                "Proposal execution requires reviewed, frozen real annotations"
            )
        validate_full_protocol(
            dict(
                documents=[
                    dict(m, year=m["financial_year"])
                    for m in (d["metadata"] for d in docs.values())
                ],
                questions=[
                    dict(
                        id=q["question_id"],
                        company_id=q["company_id"],
                        split=q["split"],
                        answerable=q["answerability"],
                    )
                    for q in questions
                ],
                annotations={
                    q["question_id"]: dict(validation_status="human_validated")
                    for q in questions
                },
            )
        )
    if data.get("corpus_hash") != digest(data["documents"]) or data.get(
        "dataset_hash"
    ) != digest({k: v for k, v in data.items() if k != "dataset_hash"}):
        raise ValueError("Dataset or corpus hash mismatch")
    return data


def snapshot(documents, questions, version, corpus_version, mode="custom"):
    data = dict(
        schema_version=4,
        taxonomy_version=VERSION,
        taxonomy_hash=digest(TAXONOMY),
        dataset_version=version,
        corpus_version=corpus_version,
        documents=documents,
        questions=questions,
        mode=mode,
        corpus_hash=digest(documents),
        synthetic=questions[0]["synthetic"] if questions else False,
    )
    data["dataset_hash"] = digest(data)
    return validate(data)
