"""Local Ollama HTTP client with file caching and timeout handling."""

import hashlib
import json
import socket
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from pyqpilot.config import Settings, load_settings


class OllamaError(RuntimeError):
    """Raised when the local Ollama server cannot complete a request."""


def _cache_file(
    cache_dir: Path,
    model: str,
    system: str,
    prompt: str,
    json_mode: bool,
) -> Path:
    """Build a deterministic cache path for a model prompt."""
    payload = json.dumps(
        {
            "model": model,
            "system": system,
            "prompt": prompt,
            "json_mode": json_mode,
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return cache_dir / f"{digest}.json"


def check_ollama_health(settings: Settings | None = None) -> tuple[bool, str]:
    """Check whether Ollama is reachable and the configured model is available."""
    cfg = settings or load_settings()
    parsed = urlparse(cfg.ollama_base_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    # Fast TCP probe avoids a multi-second HTTP timeout when Ollama is offline.
    try:
        with socket.create_connection((host, port), timeout=0.15):
            pass
    except OSError:
        return False, f"Ollama is offline ({cfg.ollama_base_url}). Run: ollama serve"

    try:
        resp = requests.get(f"{cfg.ollama_base_url}/api/tags", timeout=1.5)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        return False, f"Ollama is not reachable at {cfg.ollama_base_url}: {exc}"

    models = [item.get("name", "") for item in data.get("models", [])]
    if cfg.ollama_model not in models and f"{cfg.ollama_model}:latest" not in models:
        return (
            False,
            f"Model '{cfg.ollama_model}' not found in Ollama. Run: ollama pull {cfg.ollama_model}",
        )
    return True, f"Ollama ready ({cfg.ollama_model})"


def generate_text(
    prompt: str,
    system: str = "",
    json_mode: bool = False,
    use_cache: bool = True,
    settings: Settings | None = None,
) -> str:
    """Call local Ollama /api/generate with caching and timeout handling."""
    cfg = settings or load_settings()
    cache_dir = cfg.data_dir / "llm_cache"
    cache_path = _cache_file(cache_dir, cfg.ollama_model, system, prompt, json_mode)

    if use_cache and cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        return str(cached["response"])

    body: dict[str, Any] = {
        "model": cfg.ollama_model,
        "prompt": prompt,
        "stream": False,
    }
    if system:
        body["system"] = system
    if json_mode:
        body["format"] = "json"

    try:
        resp = requests.post(
            f"{cfg.ollama_base_url}/api/generate",
            json=body,
            # Separate short connect timeout from longer generation read timeout.
            timeout=(5, cfg.ollama_timeout_seconds),
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.Timeout as exc:
        raise OllamaError(
            f"Ollama timed out after {cfg.ollama_timeout_seconds}s."
        ) from exc
    except requests.RequestException as exc:
        raise OllamaError(
            f"Could not reach Ollama at {cfg.ollama_base_url}: {exc}"
        ) from exc
    except ValueError as exc:
        raise OllamaError("Ollama returned invalid JSON.") from exc

    text = str(data.get("response", "")).strip()
    if not text:
        raise OllamaError("Ollama returned an empty response.")

    if use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps({"model": cfg.ollama_model, "response": text}, ensure_ascii=False),
            encoding="utf-8",
        )
    return text
