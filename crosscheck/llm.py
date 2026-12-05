"""One function to talk to any model: `complete(model, messages)`.

Model names follow the LiteLLM convention, e.g.
    openrouter/google/gemini-3.5-flash   (one OPENROUTER_API_KEY, every vendor)
    ollama/gemma4:e2b        (local, free, offline)
    gemini/gemini-2.5-flash  (needs GEMINI_API_KEY)
    openai/gpt-4o-mini       (needs OPENAI_API_KEY)
    anthropic/claude-haiku-4-5 (needs ANTHROPIC_API_KEY)

If LiteLLM is installed we use it. Otherwise a small built-in HTTP client
handles the four providers above, so CrossCheck has no hard dependency on
any vendor SDK.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

import importlib.util

_HAS_LITELLM = importlib.util.find_spec("litellm") is not None
_litellm_mod = None


def _get_litellm():
    """Import LiteLLM only when a provider needs it (it is slow to import)."""
    global _litellm_mod
    if _litellm_mod is None:
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm  # type: ignore

        litellm.suppress_debug_info = True
        _litellm_mod = litellm
    return _litellm_mod


class LLMError(RuntimeError):
    pass


class ConfigError(LLMError):
    """Missing key / unknown provider: retrying will not help."""


# Simple usage counters, read by the report.
USAGE: dict[str, dict[str, float]] = {}


def _track(model: str, seconds: float) -> None:
    u = USAGE.setdefault(model, {"calls": 0, "seconds": 0.0})
    u["calls"] += 1
    u["seconds"] = round(u["seconds"] + seconds, 2)


def provider_of(model: str) -> str:
    """The API used to reach the model: ollama, openrouter, openai, gemini, anthropic."""
    p = model.split("/", 1)[0] if "/" in model else "openai"
    return "ollama" if p in ("ollama", "ollama_chat") else p


def vendor_of(model: str) -> str:
    """Who trained the model - what matters for independence.
    openrouter/google/gemini-x -> google; gemini/x -> google; ollama/llama3 -> meta."""
    parts = model.split("/")
    if parts[0] == "openrouter" and len(parts) >= 3:
        v = parts[1]
    elif parts[0] in ("ollama", "ollama_chat"):
        name = parts[-1].lower()
        v = next((vend for key, vend in (("llama", "meta-llama"), ("gemma", "google"),
                  ("qwen", "qwen"), ("mistral", "mistralai"), ("phi", "microsoft"),
                  ("deepseek", "deepseek")) if key in name), name)
    else:
        v = parts[0] if len(parts) > 1 else "openai"
    return {"gemini": "google", "meta": "meta-llama"}.get(v, v)


def complete(model: str, messages: list[dict], temperature: float = 0.2,
             max_tokens: int = 4096, timeout: int = 600, retries: int = 2) -> str:
    """Send chat messages to `model` and return the reply text."""
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            # Ollama and OpenRouter always use the built-in client (more control, faster start)
            if (_HAS_LITELLM and os.getenv("CROSSCHECK_NO_LITELLM") != "1"
                    and provider_of(model) not in ("ollama", "openrouter")):
                text = _litellm(model, messages, temperature, max_tokens, timeout)
            else:
                text = _builtin(model, messages, temperature, max_tokens, timeout)
            _track(model, time.time() - t0)
            return text
        except ConfigError:
            raise
        except Exception as e:  # network hiccups, rate limits
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise LLMError(f"{model}: {last_err}")


# ---------------------------------------------------------------- LiteLLM
def _litellm(model, messages, temperature, max_tokens, timeout) -> str:
    if model.startswith("ollama/"):
        model = "ollama_chat/" + model.split("/", 1)[1]
    resp = _get_litellm().completion(model=model, messages=messages, temperature=temperature,
                              max_tokens=max_tokens, timeout=timeout)
    return resp.choices[0].message.content or ""


# ---------------------------------------------------------------- built-in
def _post(url: str, payload: dict, headers: dict, timeout: int) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise LLMError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}") from e


def _need(var: str) -> str:
    v = os.getenv(var)
    if not v:
        raise ConfigError(f"{var} is not set. Add it to your .env file.")
    return v


def _builtin(model, messages, temperature, max_tokens, timeout) -> str:
    provider = provider_of(model)
    name = model.split("/", 1)[1] if "/" in model else model

    if provider == "ollama":
        base = os.getenv("OLLAMA_API_BASE", "http://localhost:11434")
        payload = {
            "model": name, "messages": messages, "stream": False,
            # same num_ctx on every call, otherwise Ollama reloads the model (slow on CPU)
            "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": 8192},
            "keep_alive": "60m",
        }
        if os.getenv("CROSSCHECK_OLLAMA_THINK", "0") != "1":
            payload["think"] = False  # thinking models are 10x slower on CPU
        try:
            data = _post(f"{base}/api/chat", payload, {}, timeout)
        except LLMError as e:
            if "think" not in str(e):
                raise
            payload.pop("think")  # model doesn't support the flag
            data = _post(f"{base}/api/chat", payload, {}, timeout)
        return data["message"]["content"]

    if provider == "openrouter":
        payload = {"model": name, "messages": messages, "temperature": temperature,
                   "max_tokens": max_tokens}
        if os.getenv("CROSSCHECK_REASONING", "low") != "default":
            # keep reasoning short: faster and cheaper; models without it ignore this
            payload["reasoning"] = {"effort": os.getenv("CROSSCHECK_REASONING", "low")}
        headers = {"Authorization": f"Bearer {_need('OPENROUTER_API_KEY')}",
                   "X-Title": "CrossCheck"}
        try:
            data = _post("https://openrouter.ai/api/v1/chat/completions", payload, headers, timeout)
        except LLMError as e:
            if "reasoning" not in str(e).lower():
                raise
            payload.pop("reasoning", None)
            data = _post("https://openrouter.ai/api/v1/chat/completions", payload, headers, timeout)
        if "error" in data:
            raise LLMError(str(data["error"])[:500])
        return data["choices"][0]["message"].get("content") or ""

    if provider == "openai":
        base = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
        data = _post(f"{base}/chat/completions", {
            "model": name, "messages": messages, "temperature": temperature,
            "max_completion_tokens": max_tokens,
        }, {"Authorization": f"Bearer {_need('OPENAI_API_KEY')}"}, timeout)
        return data["choices"][0]["message"]["content"] or ""

    if provider == "anthropic":
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        rest = [m for m in messages if m["role"] != "system"]
        payload = {"model": name, "messages": rest, "max_tokens": max_tokens,
                   "temperature": temperature}
        if system:
            payload["system"] = system
        data = _post("https://api.anthropic.com/v1/messages", payload, {
            "x-api-key": _need("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"}, timeout)
        return "".join(b.get("text", "") for b in data["content"])

    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY") or _need("GOOGLE_API_KEY")
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [{"role": "model" if m["role"] == "assistant" else "user",
                     "parts": [{"text": m["content"]}]}
                    for m in messages if m["role"] != "system"]
        payload = {"contents": contents,
                   "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{name}:generateContent")
        data = _post(url, payload, {"x-goog-api-key": key}, timeout)
        parts = data["candidates"][0]["content"].get("parts", [])
        return "".join(p.get("text", "") for p in parts)

    raise ConfigError(f"Unknown provider '{provider}'. Install litellm for more providers.")
