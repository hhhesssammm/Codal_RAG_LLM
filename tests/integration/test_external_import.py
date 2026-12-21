"""Exercise the data CLI with nonfinancial fixtures and pinned inventory keys."""

from hashlib import sha256
from io import BytesIO
import json
import pytest

from codal_rag.benchmark.external import acquisition, snapshot
from codal_rag.benchmark.external.registry import Corpus, Track
from codal_rag.cli import main
from codal_rag.storage.json_io import digest, load_json


@pytest.fixture
def release(tmp_path, monkeypatch):
    docs = list(acquisition.documents(Corpus.PAPER))
    cited = list(acquisition.documents(Corpus.NOTEBOOK))
    meta = [dict(doc_name=n, company="ACME", doc_period=2023) for n in docs]
    lookup = {x["doc_name"]: x for x in meta}
    extra = next(n for n in docs if n not in cited)
    meta.append(dict(lookup[extra], doc_period=2022))
    questions = [
        dict(
            financebench_id=f"ID-{i}",
            question="Question",
            answer="HIDDEN",
            company="ACME",
            question_type="HIDDEN",
            dataset_subset_label="OPEN_SOURCE",
            doc_name=n,
            evidence=[
                dict(
                    doc_name=n,
                    evidence_page_num=0,
                    evidence_text_full_page="HIDDEN",
                    evidence_text="HIDDEN",
                )
            ],
        )
        for i in range(150)
        for n in [cited[i % 84]]
    ]
    merged = [{**x, **lookup[x["doc_name"]]} for x in questions]

    def lines(items):
        return "".join(json.dumps(x) + "\n" for x in items).encode()

    def fin(ids):
        return json.dumps(
            [
                {
                    "id": i,
                    "question": "Q",
                    "answer": "HIDDEN",
                    "context": json.dumps({"X": ["", "synthetic"], "Y": ["paragraph"]}),
                    "professional knowledge list": ["option"],
                    "numerical_values": [],
                    "clauses": json.dumps(
                        [
                            dict(
                                cid=0,
                                clause="HIDDEN",
                                inference=[],
                                evidence={"X": [1], "Y": [0]},
                                code="raise AssertionError()",
                                code_execution_result="",
                                **{"professional knowledge": ""},
                            )
                        ]
                    ),
                }
                for i in ids
            ]
        ).encode()

    content = dict(
        questions=lines(questions),
        metadata=lines(meta),
        merged=lines(merged),
        validation=fin(range(302)),
        test=fin(range(302, 1008)),
    )

    def asset(key, b):
        return acquisition.Artifact(
            "https://example.invalid/" + key, sha256(b).hexdigest(), len(b)
        )

    for k, b in content.items():
        monkeypatch.setitem(acquisition.SOURCES, k, asset(k, b))
    pdf = {n: asset(n, n.encode()) for n in docs}
    content.update({n: n.encode() for n in docs})

    def documents(corpus):
        if corpus == Corpus.NONE:
            return {}
        return {k: pdf[k] for k in (docs if corpus == Corpus.PAPER else cited)}

    monkeypatch.setattr(acquisition, "documents", documents)
    monkeypatch.setattr(snapshot, "documents", documents)
    monkeypatch.setattr(
        snapshot,
        "pins",
        lambda: {
            k: dict(public=k in cited, sha256=v.sha256, pages=1) for k, v in pdf.items()
        },
    )
    monkeypatch.setattr(
        acquisition,
        "urlopen",
        lambda url, timeout: BytesIO(content[url.rsplit("/", 1)[1]]),
    )
    return tmp_path / "cache", extra


def test_pinned_cli_private_import_and_runtime_namespaces(
    release, tmp_path, monkeypatch, capsys
):
    cache, extra = release
    args = ["--cache", str(cache), "--corpus", "metadata360"]
    assert main(["external", "acquire", *args]) == 0
    assert json.loads(capsys.readouterr().out)["verified_pdfs"] == 360
    monkeypatch.setattr(
        acquisition, "urlopen", lambda *a, **kw: pytest.fail("unexpected network")
    )
    assert main(["external", "acquire", *args]) == 0
    for corpus, n in [("metadata360", 360), ("notebook84", 84)]:
        out = tmp_path / corpus
        cmd = [
            "external",
            "import",
            "--corpus",
            corpus,
            "--cache",
            str(cache),
            "--output",
            str(out),
        ]
        assert main(cmd) == 0
        private = out / "private"
        manifest = load_json(private / "manifest.json")
        signature = manifest.pop("manifest_hash")
        assert signature == digest(manifest)
        assert len(manifest["verified_documents"]) == n
        assert manifest["registry"]["financebench"]["license"] == "CC BY-NC 4.0"
        for path, sha in manifest["output_sha256"].items():
            assert sha256((out / path).read_bytes()).hexdigest() == sha
        report = load_json(private / "integrity.json")
        assert report["documents"]["conflicting_periods"] == {extra: [2022, 2023]}
        assert report["financebench"]["imported"] == 150
        assert report["finlfqa"]["test"]["imported"] == 706
        assert report["finlfqa"]["validation"]["blank_slots"] == 302
        assert len(load_json(private / "overlap-labels.json")) == 706
        assert len(load_json(private / "document-inventory.json")) == 360
        assert load_json(private / "finlfqa-test.json")[0]["raw"]["answer"] == "HIDDEN"
        runtime = out / "runtime"
        assert {x.name for x in runtime.iterdir()} == {
            t.value for t in (Track.SHARED, Track.SUPPLIED, Track.DERIVED)
        }
        for path in runtime.rglob("*.json"):
            text = path.read_text(encoding="utf-8")
            assert (
                "HIDDEN" not in text
                and "AssertionError" not in text
                and "intersections" not in text
            )
        pool = runtime / Track.SHARED.value / corpus
        assert len(load_json(pool / "documents.json")) == n
        assert "doc_name" not in load_json(pool / "questions.json")[0]
        assert (
            load_json(runtime / Track.SUPPLIED.value / "test" / "questions.json")[0][
                "context"
            ]["X"][0]
            == ""
        )
        assert (
            "context"
            not in load_json(runtime / Track.DERIVED.value / "test" / "questions.json")[
                0
            ]
        )
        assert main(cmd) == 2
        assert load_json(private / "manifest.json")["manifest_hash"] == signature


def test_missing_document_and_corruption_are_distinct(release, tmp_path):
    cache, _ = release
    acquisition.acquire(cache, Corpus.NOTEBOOK)
    doc = next(iter(acquisition.documents(Corpus.NOTEBOOK).values()))
    doc.path(cache).unlink()
    result = snapshot.import_snapshot(cache, tmp_path / "less", Corpus.NOTEBOOK)
    assert result["documents"]["available"] == 83
    assert result["financebench"]["imported"] == 150
    assert result["financebench"]["flags"]["missing_original_document"] > 0
    assert not (tmp_path / "less" / "runtime" / Track.SHARED.value).exists()
    doc.path(cache).write_bytes(b"bad")
    with pytest.raises(ValueError):
        snapshot.import_snapshot(cache, tmp_path / "damaged", Corpus.NOTEBOOK)
    assert not (tmp_path / "damaged").exists()
    with pytest.raises(ValueError):
        snapshot.import_snapshot(cache, cache / "unsafe", Corpus.NONE)


def test_cli_without_documents_and_reject_corrupt_source(release, tmp_path):
    cache, _ = release
    acquisition.acquire(cache, Corpus.NONE)
    report = snapshot.import_snapshot(cache, tmp_path / "only", Corpus.NONE)
    assert report["documents"]["selected"] == 0
    assert report["financebench"]["document_available"] == 0
    assert report["financebench"]["metric_eligible"] == 150
    acquisition.SOURCES["test"].path(cache).write_bytes(b"[]")
    with pytest.raises(ValueError, match="Checksum"):
        snapshot.import_snapshot(cache, tmp_path / "invalid", Corpus.NONE)
    assert not (tmp_path / "invalid").exists()


def test_document_snapshot_boundary_and_integrity(release, tmp_path):
    from codal_rag.benchmark.external.sources import check_snapshot
    from codal_rag.benchmark.external.processing import prepare
    from codal_rag.storage.json_io import save_json

    cache, extra = release
    pool = Corpus.NOTEBOOK
    acquisition.acquire(cache, pool)
    source = tmp_path / "source"
    snapshot.import_snapshot(cache, source, pool)
    out = tmp_path / "prepared"
    assert (
        main(
            [
                "external",
                "documents",
                "--snapshot",
                str(source),
                "--cache",
                str(cache),
                "--corpus",
                pool.value,
                "--output",
                str(out),
            ]
        )
        == 0
    )
    docs = load_json(
        out / "runtime" / Track.SHARED.value / pool.value / "inventory.json"
    )
    assert len(docs["inventory"]) == 84 and extra not in docs["inventory"]
    for path in (out / "runtime").rglob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert (
            "HIDDEN" not in text
            and "evidence" not in text
            and "raise AssertionError" not in text
        )
        if Track.DERIVED.value in path.parts:
            assert "original_id" not in text and "paragraph_index" not in text
    assert (out / "private" / "attributions-test.json").exists()
    with pytest.raises(FileExistsError):
        prepare("documents", source, cache, pool, out)
    with pytest.raises(ValueError):
        prepare("documents", source, cache, pool, cache / "nested")
    with pytest.raises(ValueError):
        check_snapshot(source, cache, Corpus.PAPER)
    path = source / "runtime" / Track.SUPPLIED.value / "test" / "questions.json"
    initial = path.read_bytes()
    path.write_bytes(b"[]")
    with pytest.raises(ValueError, match="artifact"):
        prepare("documents", source, cache, pool, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
    path.write_bytes(initial)
    manifest = source / "private" / "manifest.json"
    record = load_json(manifest)
    record.pop("manifest_hash")
    record["sources"]["questions"]["sha256"] = "changed"
    save_json(dict(record, manifest_hash=digest(record)), manifest)
    with pytest.raises(ValueError, match="revision"):
        check_snapshot(source, cache, pool)
