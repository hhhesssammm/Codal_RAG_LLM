"""Explicit opt-in checks; excluded from the default offline test suite."""
import os
import pytest


@pytest.mark.external
def test_cached_multilingual_e5():
    if os.getenv('CODAL_RUN_MODEL_TESTS') != '1':
        pytest.skip('Set CODAL_RUN_MODEL_TESTS=1 after caching the model')
    from codal_rag.indexing.embeddings import EmbeddingModel
    model = EmbeddingModel('intfloat/multilingual-e5-base', local_files_only=True)
    assert model.encode_passages(['فروش شرکت کاهش یافت']).shape == (1, model.dimension)
    assert model.encode_query('فروش شرکت').shape == (1, model.dimension)


@pytest.mark.external
def test_live_provider():
    if os.getenv('CODAL_RUN_API_TESTS') != '1':
        pytest.skip('Set CODAL_RUN_API_TESTS=1 to authorize a live, potentially billable API request')
    from codal_rag.models import EvidenceItem
    from codal_rag.extraction.three_level import ThreeLevelExtractor
    evidence = EvidenceItem('E1',1,'demo_chunk','demo_doc','فروش شرکت کاهش یافته است.','paragraph',[])
    output = ThreeLevelExtractor().extract('فروش شرکت چه تغییری کرده است؟',[evidence])
    assert output['explicit']


@pytest.mark.external
def test_converter_page_identity(tmp_path):
    """Real adapter, synthetic source. No network or financial facts."""
    pytest.importorskip("pymupdf4llm")
    import pymupdf
    from codal_rag.documents.ingestion import PyMuPDF4LLM
    path=tmp_path/"fixture.pdf"
    with pymupdf.open() as pdf:
        for i in [1,2]:
            pdf.new_page().insert_text((50,80),f"Synthetic layout fixture page {i} and second line of text")
        pdf.save(path)
    pages=PyMuPDF4LLM().convert(path)
    assert [n for n,_ in pages]==[1,2]
    assert all(f"page {n}" in text for n,text in pages)
