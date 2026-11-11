from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest
from app.config import settings
from app.llm import Provider
from app.models import RequirementsDraft
from app.samples import sample_draft


def test_gemini_structured_adapter_without_network(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key-not-real")
    expected = sample_draft("rental")
    response = SimpleNamespace(
        text=expected.model_dump_json(),
        usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=200),
    )
    client = MagicMock()
    client.__enter__.return_value = client
    client.models.generate_content.return_value = response
    with patch("google.genai.Client", return_value=client):
        provider = Provider({"mode": "gemini", "brief": "A rental application with customer reservations."})
        result = provider.analyse()
    assert isinstance(result, RequirementsDraft)
    assert provider.usage[0]["input_tokens"] == 100
    assert client.models.generate_content.call_args.kwargs["config"].response_schema is RequirementsDraft


def test_empty_model_output_is_visible(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key-not-real")
    client = MagicMock()
    client.__enter__.return_value = client
    client.models.generate_content.return_value = SimpleNamespace(text=None, usage_metadata=None)
    with patch("google.genai.Client", return_value=client), pytest.raises(ValueError, match="no usable output"):
        Provider({"mode": "gemini", "brief": "Test"}).analyse()
