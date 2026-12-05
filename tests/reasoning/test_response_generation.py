import os
from unittest.mock import Mock, patch

from app.reasoning.response_generation import (
    DEFAULT_MODEL,
    SYNTHETIC_LABEL,
    SYSTEM_PROMPT,
    generate_technician_response,
)


def client_with_response(content="Grounded technician response."):
    client = Mock()
    client.chat.return_value = {
        "choices": [{"message": {"content": content}}],
    }
    return client


def test_passes_task_23_context_unchanged_to_openrouter():
    context = "Technician Query\nCheck P0A80\n\nSafety / Evidence Notes"
    client = client_with_response()

    generate_technician_response(context, client=client)

    assert client.chat.call_args.kwargs["messages"][1] == {"role": "user", "content": context}


def test_system_prompt_requires_grounding_safety_and_synthetic_labels():
    assert "Use only the supplied diagnostic context as evidence." in SYSTEM_PROMPT
    assert SYNTHETIC_LABEL in SYSTEM_PROMPT
    assert "high-voltage safety information" in SYSTEM_PROMPT
    assert "qualified service personnel" in SYSTEM_PROMPT


def test_uses_configured_model():
    client = client_with_response()

    with patch.dict(os.environ, {"OPENROUTER_MODEL": "vendor/custom-model"}):
        generate_technician_response("Evidence", client=client)

    assert client.chat.call_args.kwargs["model"] == "vendor/custom-model"


def test_uses_openrouter_default_model_and_returns_response_string():
    client = client_with_response("Use the documented procedure.")

    with patch.dict(
        os.environ,
        {"OPENROUTER_API_KEY": "test-key"},
        clear=True,
    ):
        response = generate_technician_response("Evidence", client=client)

    assert client.chat.call_args.kwargs["model"] == DEFAULT_MODEL
    assert response == "Use the documented procedure."
    assert isinstance(response, str)


def test_empty_model_configuration_fails_clearly_without_calling_openrouter():
    client = client_with_response()

    with patch.dict(os.environ, {"OPENROUTER_MODEL": ""}):
        try:
            generate_technician_response("Evidence", client=client)
        except ValueError as error:
            assert str(error) == "OPENROUTER_MODEL must be set to a non-empty model name."
        else:
            raise AssertionError("Expected an empty OPENROUTER_MODEL to raise ValueError")

    client.chat.assert_not_called()


def test_requires_backend_openrouter_api_key_without_calling_provider():
    with patch.dict(os.environ, {}, clear=True):
        try:
            generate_technician_response("Evidence")
        except ValueError as error:
            assert str(error) == "OPENROUTER_API_KEY must be set in the backend environment."
        else:
            raise AssertionError("Expected missing API key to raise ValueError")


def test_sends_openrouter_model_and_messages_as_chat_completion():
    from app.reasoning.response_generation import OpenRouterClient

    client = OpenRouterClient("test-key", timeout=10)
    response = Mock()
    response.json.return_value = {
        "choices": [{"message": {"content": "Grounded response."}}],
    }
    with patch("requests.post", return_value=response) as post:
        result = client.chat(
            model="vendor/model",
            messages=[{"role": "user", "content": "Evidence"}],
            max_tokens=120,
            temperature=0.1,
        )

    assert result["choices"][0]["message"]["content"] == "Grounded response."
    assert post.call_args.args[0] == "https://openrouter.ai/api/v1/chat/completions"
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test-key"
    assert post.call_args.kwargs["json"]["model"] == "vendor/model"
    assert post.call_args.kwargs["json"]["max_tokens"] == 120
