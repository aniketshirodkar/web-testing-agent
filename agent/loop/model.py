"""OpenAI-compatible chat client for https://api.x.ai/v1.

Model ids were copied on 2026-12-02 from https://docs.x.ai/docs/models,
which redirects to https://docs.grok.com/developers/models, plus the
model pages linked there:

- grok-4.3 is the fast model ("Fast, reliable model with strong tool
  calling and instruction following"). Action choice uses it.
- grok-4.6 reviews the run. grok-4.7 is the flagship and writes the
  closing report. Both use the same text rates on the 2026-12-03 models page.

Prices below are the text rates on that page, USD per token.
A prompt of 200_000 tokens or more is billed entirely at the long-context
rates. Cached input is priced only for the cached share of the prompt.
"""

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

BASE_URL = "https://api.x.ai/v1"
CHAT_COMPLETIONS_PATH = "/chat/completions"

FAST_MODEL = "grok-4.3"
REVIEW_MODEL = "grok-4.6"
STRONG_MODEL = "grok-4.7"

MODEL_FOR_PURPOSE = {
    "action": FAST_MODEL,
    "review": REVIEW_MODEL,
    "finding": STRONG_MODEL,
    "report": STRONG_MODEL,
}

LONG_CONTEXT_TOKENS = 200_000

# USD per token. Short rates apply when the prompt is under 200_000 tokens.
RATES = {
    "grok-4.3": {
        "input": 1.25 / 1_000_000,
        "cached_input": 0.20 / 1_000_000,
        "output": 2.50 / 1_000_000,
        "input_long": 2.50 / 1_000_000,
        "cached_input_long": 0.40 / 1_000_000,
        "output_long": 5.00 / 1_000_000,
    },
    "grok-4.6": {
        "input": 2.00 / 1_000_000,
        "cached_input": 0.50 / 1_000_000,
        "output": 6.00 / 1_000_000,
        "input_long": 4.00 / 1_000_000,
        "cached_input_long": 1.00 / 1_000_000,
        "output_long": 12.00 / 1_000_000,
    },
    "grok-4.7": {
        "input": 2.00 / 1_000_000,
        "cached_input": 0.50 / 1_000_000,
        "output": 6.00 / 1_000_000,
        "input_long": 4.00 / 1_000_000,
        "cached_input_long": 1.00 / 1_000_000,
        "output_long": 12.00 / 1_000_000,
    },
}

# Default pre-call ceiling. grok-4.7 is the dearer model we call, and the
# estimate assumes a cache miss. 24_000 input + 8_000 output stays under
# the 200k tier: 24000 * $2/1M + 8000 * $6/1M = $0.096.
DEFAULT_WORST_INPUT_TOKENS = 24_000
DEFAULT_WORST_OUTPUT_TOKENS = 8_000


class MissingApiKeyError(RuntimeError):
    """XAI_API_KEY is missing, so the client will not call the network."""


class ModelRefusal(RuntimeError):
    """The provider declined this request (HTTP 403 permission-denied)."""


@dataclass
class ModelResponse:
    content: str
    model: str
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int


def model_for_purpose(purpose: str) -> str:
    try:
        return MODEL_FOR_PURPOSE[purpose]
    except KeyError:
        raise ValueError(f"unknown model purpose {purpose!r}") from None


def cost_usd(model: str, input_tokens: int, cached_input_tokens: int, output_tokens: int) -> float:
    """Price one call. Cached tokens are not also charged as fresh input."""
    rates = RATES[model]
    prompt = max(0, int(input_tokens))
    cached = min(max(0, int(cached_input_tokens)), prompt)
    fresh = prompt - cached
    output = max(0, int(output_tokens))
    long_context = prompt >= LONG_CONTEXT_TOKENS
    if long_context:
        return (
            fresh * rates["input_long"]
            + cached * rates["cached_input_long"]
            + output * rates["output_long"]
        )
    return fresh * rates["input"] + cached * rates["cached_input"] + output * rates["output"]


def conservative_worst_case_usd(prompt_characters: int = 0) -> float:
    """Worst-case USD for the next call, before it is sent.

    Uses grok-4.7 uncached rates. Input tokens are at least
    DEFAULT_WORST_INPUT_TOKENS, or the UTF-8 byte bound supplied by the runner including message framing.
    """
    guessed_input = max(DEFAULT_WORST_INPUT_TOKENS, int(prompt_characters))
    return cost_usd(STRONG_MODEL, guessed_input, 0, DEFAULT_WORST_OUTPUT_TOKENS)


def default_worst_case_cost_usd() -> float:
    """The constant ceiling used when the prompt is still small."""
    return conservative_worst_case_usd(0)


class ModelClient:
    """Chat completions against https://api.x.ai/v1. Raises if no API key."""

    def __init__(self, api_key: str | None = None, base_url: str = BASE_URL):
        if api_key is None:
            api_key = os.environ.get("XAI_API_KEY", "")
        api_key = (api_key or "").strip()
        if not api_key:
            raise MissingApiKeyError(
                "XAI_API_KEY is not set. Refusing to call the model at "
                "https://api.x.ai/v1. Export XAI_API_KEY or pass api_key=."
            )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def complete(self, messages: list[dict], *, purpose: str, timeout: float = 120, _sleep=time.sleep) -> ModelResponse:
        if not self.api_key:
            raise MissingApiKeyError(
                "XAI_API_KEY is not set. Refusing to call the model at https://api.x.ai/v1."
            )
        model = model_for_purpose(purpose)
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": DEFAULT_WORST_OUTPUT_TOKENS,
            "response_format": {"type": "json_object"},
        }
        request = urllib.request.Request(
            self.base_url + CHAT_COMPLETIONS_PATH,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        started = time.perf_counter()
        raw = _post_chat(request, timeout, _sleep)
        latency_ms = int((time.perf_counter() - started) * 1000)
        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError("xAI chat completions returned non-JSON") from exc
        content = _message_content(body)
        input_tokens, cached_tokens, output_tokens = _usage(body)
        return ModelResponse(
            content=content,
            model=model,
            input_tokens=input_tokens,
            cached_input_tokens=cached_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd(model, input_tokens, cached_tokens, output_tokens),
            latency_ms=latency_ms,
        )


_CAPACITY_CODES = {429, 500, 502, 503}
_CAPACITY_BACKOFF_S = (20, 40, 80, 120, 180)


def _post_chat(request, timeout, sleep):
    last_detail = ""
    last_code = None
    for attempt, wait in enumerate((*_CAPACITY_BACKOFF_S, None)):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            last_code = exc.code
            last_detail = exc.read().decode("utf-8", "replace")[:500]
            if exc.code == 403 and "permission-denied" in last_detail:
                raise ModelRefusal(f"xAI declined the request: {last_detail}") from None
            if exc.code not in _CAPACITY_CODES or wait is None:
                raise RuntimeError(
                    f"xAI chat completions failed with HTTP {exc.code}: {last_detail}"
                ) from None
            sleep(wait)
        except urllib.error.URLError as exc:
            raise RuntimeError(f"xAI chat completions request failed: {exc.reason}") from None
    raise RuntimeError(
        f"xAI chat completions failed with HTTP {last_code}: {last_detail}"
    )


def _message_content(body: dict) -> str:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("xAI chat completions response had no message content") from exc
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                parts.append(str(part.get("text") or ""))
        return "".join(parts)
    if content is None:
        return ""
    return content if isinstance(content, str) else str(content)


def _usage(body: dict) -> tuple[int, int, int]:
    usage = body.get("usage") or {}
    input_tokens = int(usage.get("prompt_tokens") or 0)
    output_tokens = int(usage.get("completion_tokens") or 0)
    details = usage.get("prompt_tokens_details") or {}
    cached = details.get("cached_tokens")
    if cached is None:
        cached = usage.get("cached_tokens") or 0
    cached_tokens = int(cached)
    if cached_tokens > input_tokens:
        cached_tokens = input_tokens
    if cached_tokens < 0:
        cached_tokens = 0
    return input_tokens, cached_tokens, output_tokens
