"""Generate grounded technician responses through the OpenRouter API."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any, Protocol

DEFAULT_MODEL = "openai/gpt-4o-mini"
DEFAULT_NUM_PREDICT = 220
DEFAULT_TEMPERATURE = 0.1
DEFAULT_TIMEOUT_SECONDS = 100.0
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
SYNTHETIC_LABEL = "SIMULATED/DEMO DATA — NOT OFFICIAL DOCUMENTATION"

SYSTEM_PROMPT = f"""You are an AI technician assistant.
Use only the supplied diagnostic context as evidence. Do not invent vehicle
specifications, thresholds, causes, procedures, or repair steps. If the context
does not support an answer, say so.

Respond with these sections: Fault Explanation, Troubleshooting Procedure,
Repair Recommendation, Evidence / Sources, and Safety Information. Cite the
chunk_id, section, and page supplied in the evidence. Clearly retain and label
all {SYNTHETIC_LABEL} knowledge as simulated/demo data, not official
documentation. Preserve all high-voltage safety information. State that all
recommendations must be verified by qualified service personnel.
"""


class ChatCompletionClient(Protocol):
    def chat(self, **kwargs: Any) -> Any: ...


def _configured_model(model: str | None) -> str:
    configured_model = model if model is not None else os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL)
    if not configured_model or not configured_model.strip():
        raise ValueError("OPENROUTER_MODEL must be set to a non-empty model name.")
    return configured_model.strip()


class OpenRouterClient:
    def __init__(self, api_key: str, timeout: float) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, **kwargs: Any) -> Any:
        import requests

        payload = {
            "model": kwargs["model"],
            "messages": kwargs["messages"],
            "stream": False,
            "max_tokens": kwargs["max_tokens"],
            "temperature": kwargs["temperature"],
        }
        response = requests.post(
            OPENROUTER_API_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "http://localhost:5173"),
                "X-Title": os.getenv("OPENROUTER_APP_NAME", "Elespa AI Technician Assistant"),
            },
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()


def _default_client() -> ChatCompletionClient:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY must be set in the backend environment.")
    timeout = float(os.getenv("OPENROUTER_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    if timeout <= 0:
        raise ValueError("OPENROUTER_TIMEOUT_SECONDS must be greater than zero.")
    return OpenRouterClient(api_key=api_key, timeout=timeout)


def _num_predict() -> int:
    value = int(os.getenv("OPENROUTER_MAX_TOKENS", str(DEFAULT_NUM_PREDICT)))
    if value <= 0:
        raise ValueError("OPENROUTER_MAX_TOKENS must be greater than zero.")
    return value


def _response_content(response: Any) -> str:
    choices = response.get("choices") if isinstance(response, Mapping) else getattr(response, "choices", None)
    if choices and len(choices) > 0:
        choice = choices[0]
        message = choice.get("message") if isinstance(choice, Mapping) else getattr(choice, "message", None)
    else:
        message = response.get("message") if isinstance(response, Mapping) else getattr(response, "message", None)
    content = message.get("content") if isinstance(message, Mapping) else getattr(message, "content", None)
    if not isinstance(content, str):
        raise ValueError("OpenRouter returned a response without message content.")
    return content


def generate_technician_response(
    diagnostic_context: str,
    *,
    client: ChatCompletionClient | None = None,
    model: str | None = None,
) -> str:
    """Generate a grounded response while passing Task 2.3 context unchanged."""
    if not diagnostic_context:
        raise ValueError("diagnostic_context must not be empty.")

    configured_model = _configured_model(model)
    openrouter_client = client or _default_client()
    num_predict = _num_predict()
    response = openrouter_client.chat(
        model=configured_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": diagnostic_context},
        ],
        max_tokens=num_predict,
        temperature=float(
            os.getenv("OPENROUTER_TEMPERATURE", str(DEFAULT_TEMPERATURE))
        ),
    )
    return _response_content(response)
