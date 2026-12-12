from pathlib import Path
import pytest
from codal_rag.storage.json_io import save_json
from codal_rag.documents.ingestion import Archive, Markdown
from codal_rag.benchmark.schema import snapshot
from codal_rag.experiments.manager import execute
from codal_rag.experiments.registry import Settings
from codal_rag.experiments.report import export, evaluate
from codal_rag.extraction.tokens import Estimate
from tests.integration.test_thesis import Fixture
from tests.unit.test_studio import sample
from tests.unit.test_documents import TEXT, META


def test_new_pages(tmp_path, smoke_config, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    root = smoke_config.path("codalbench")
    path = save_json(smoke_config.public_dict(), tmp_path / "cfg.json")
    monkeypatch.setenv("CODAL_CONFIG", str(path))
    app = AppTest.from_file(
        str(Path(__file__).parents[2] / "apps" / "streamlit_app.py")
    ).run()

    def click(label, value):
        next(x for x in app.radio if x.label == label).set_value(value).run(timeout=10)
        assert not app.exception and not app.error

    click("فضای کار", "studio")
    archive = Archive(root / "archive")
    archive.register(TEXT.encode("utf-8"), META, Markdown())
    click("فعالیت", "برچسب‌گذاری")
    assert any(x.label == "متن گزاره" for x in app.text_input)
    click("فعالیت", "مدیریت بنچمارک")
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    save_json(data, root / "datasets" / "1.json")
    path = execute(
        data,
        smoke_config,
        Settings(smoke=True),
        ["P2", "B2"],
        root / "runs" / "fixture",
        generator=Fixture(),
        counter=Estimate(),
    )
    export(evaluate(data, path), path)
    click("فضای کار", "laboratory")
    click("حالت آزمایش", "کاوش شواهد")
    assert any(x.label == "گزاره برای ردیابی" for x in app.selectbox)
    click("حالت آزمایش", "داشبورد پژوهش")
    assert any(x.label == "جدول CSV" for x in app.get("download_button"))
