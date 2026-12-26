import pytest
from unittest.mock import patch, MagicMock
import json
import datetime
from app.ingest import ingest_clone_data

@pytest.fixture
def mock_settings(tmp_path):
    with patch("app.ingest.get_settings") as mock_get_settings:
        settings = MagicMock()
        data_path = tmp_path / "data"
        data_path.mkdir()
        
        # Create dummy file
        (data_path / "doc1.txt").write_text("Hello world")
        
        settings.get_clone_data_path.return_value = data_path
        settings.get_clone_persona_path.return_value = data_path / "persona.yaml"
        mock_get_settings.return_value = settings
        yield settings, data_path


def test_ingestion_state_preservation_on_exit(mock_settings):
    settings, data_path = mock_settings
    
    # Mock embed_texts to raise Quota depleted on the first yield
    async def mock_embed_texts(*args, **kwargs):
        raise RuntimeError("Quota depleted")
        yield [], 0
        
    with patch("app.ingest.embed_texts", side_effect=mock_embed_texts):
        import asyncio
        asyncio.run(ingest_clone_data("test_clone"))
        
    state_file = data_path.parent / "ingestion_state.json"
    assert state_file.exists()
    
    with open(state_file) as f:
        state = json.load(f)
        
    # Assuming the state is saved when Quota depleted is caught
    assert "last_file" in state
    assert "date" in state
    assert state["date"] == datetime.date.today().isoformat()


def test_ingestion_uses_real_embed_texts_document_mode(mock_settings):
    import asyncio

    mock_emb = MagicMock()
    mock_emb.values = [0.5] * 512
    mock_resp = MagicMock()
    mock_resp.embeddings = [mock_emb]
    mock_sdk = MagicMock()
    mock_sdk.models.embed_content.return_value = mock_resp

    added_embeddings: list[list[float]] = []

    async def fake_add_documents(*args, **kwargs):
        added_embeddings.extend(kwargs["embeddings"])
        return len(kwargs["embeddings"])

    with (
        patch("app.embedder._get_client", return_value=mock_sdk),
        patch("app.ingest.add_documents", side_effect=fake_add_documents),
    ):
        stats = asyncio.run(ingest_clone_data("test_clone"))

    call_kwargs = mock_sdk.models.embed_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-embedding-001"
    assert call_kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert call_kwargs["config"].output_dimensionality == 512
    assert stats.chunks_created >= 1
    assert len(added_embeddings[0]) == 512
