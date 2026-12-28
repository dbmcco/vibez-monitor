"""Shared task-based model routing for backend inference."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

PROVIDER_CREDENTIAL_ENVS = {
    "openai": ("VIBEZ_OPENAI_API_KEY", "OPENAI_API_KEY"),
    "anthropic": ("VIBEZ_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
    "openrouter": ("VIBEZ_OPENROUTER_API_KEY", "OPENROUTER_API_KEY"),
}
DEFAULT_OLLAMA_EMBEDDING_INPUT_MAX_CHARS = 1600
COGNITION_REGISTRY_FILENAME = "cognition-presets.toml"


@dataclass(frozen=True)
class ModelRoute:
    provider: str
    model: str
    mode: str
    max_tokens: int
    temperature: float
    timeout_ms: int
    base_url: str | None = None
    dimensions: int | None = None


def default_manifest_path() -> Path:
    return Path("config/model-routing.json")


def _resolve_manifest_path(manifest_path: Path | str | None = None) -> Path:
    path = Path(manifest_path) if manifest_path is not None else default_manifest_path()
    if path.is_absolute():
        return path
    cwd_path = Path.cwd() / path
    if cwd_path.exists():
        return cwd_path
    return Path(__file__).resolve().parents[2] / path


def default_cognition_registry_path() -> Path:
    raw = (
        os.environ.get("VIBEZ_COGNITION_PRESETS_PATH")
        or os.environ.get("PAIA_COGNITION_PRESETS_PATH")
        or ""
    )
    if raw:
        return Path(raw)
    return Path("config") / COGNITION_REGISTRY_FILENAME


def _resolve_repo_file_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    cwd_path = Path.cwd() / path
    if cwd_path.exists():
        return cwd_path
    return Path(__file__).resolve().parents[2] / path


def _registry_table(tables: Any, dotted: str) -> Any:
    """Find a registry table whether the TOML name was quoted, flat or nested."""
    if not isinstance(tables, dict):
        return None
    direct = tables.get(dotted)
    if isinstance(direct, dict):
        return direct
    head, _, rest = dotted.partition(".")
    if not rest:
        return None
    head_table = tables.get(head)
    if not isinstance(head_table, dict):
        return None
    if rest in head_table and isinstance(head_table[rest], dict):
        return head_table[rest]
    return _registry_table(head_table, rest)


def load_cognition_registry(registry_path: Path | str | None = None) -> dict:
    import tomllib

    resolved = _resolve_repo_file_path(
        Path(registry_path) if registry_path is not None else default_cognition_registry_path()
    )
    with resolved.open("rb") as handle:
        return tomllib.load(handle)


def _resolve_registry_route(registry: dict, registry_route: str) -> dict:
    route = _registry_table(registry, f"model_routes.{registry_route}")
    if not isinstance(route, dict):
        raise ValueError(f"unknown cognition registry route: {registry_route}")
    surface_name = route.get("surface")
    surface = (
        _registry_table(registry, f"provider_surfaces.{surface_name}")
        if surface_name
        else None
    )
    timeout_seconds = route.get("request_timeout_seconds")
    if timeout_seconds is None and isinstance(surface, dict):
        timeout_seconds = surface.get(
            "complete_timeout_seconds", surface.get("continue_timeout_seconds")
        )
    resolved: dict[str, Any] = {
        "provider": route.get("provider"),
        "model": route.get("model"),
        "mode": route.get("mode"),
        "max_tokens": route.get("max_tokens_default"),
        "temperature": route.get("temperature_default"),
        "base_url": surface.get("base_url") if isinstance(surface, dict) else None,
    }
    if timeout_seconds is not None:
        resolved["timeout_ms"] = int(float(timeout_seconds) * 1000)
    return {key: value for key, value in resolved.items() if value is not None}


def load_routes(manifest_path: Path | str | None = None) -> dict[str, ModelRoute]:
    path = _resolve_manifest_path(manifest_path)
    payload = json.loads(path.read_text())
    if payload.get("version") != 1:
        raise ValueError(f"unsupported model routing manifest version: {payload.get('version')}")
    routes_raw = payload.get("routes")
    if not isinstance(routes_raw, dict):
        raise ValueError("model routing manifest must include a routes object")

    registry: dict | None = None
    routes: dict[str, ModelRoute] = {}
    for task_id, raw_route in routes_raw.items():
        if not isinstance(raw_route, dict):
            raise ValueError(f"route {task_id} must be an object")
        entry = dict(raw_route)
        registry_route = entry.pop("registry_route", None)
        if registry_route is not None:
            if registry is None:
                registry = load_cognition_registry()
            entry = {**_resolve_registry_route(registry, str(registry_route)), **entry}
        for field in ("provider", "model", "mode"):
            if entry.get(field) in (None, ""):
                raise ValueError(f"incomplete model route: {task_id} (missing {field})")
        max_tokens = entry.get("max_tokens")
        temperature = entry.get("temperature")
        timeout_ms = entry.get("timeout_ms")
        routes[task_id] = ModelRoute(
            provider=str(entry["provider"]),
            model=str(entry["model"]),
            mode=str(entry["mode"]),
            max_tokens=int(max_tokens) if max_tokens is not None else 0,
            temperature=float(temperature) if temperature is not None else 0.0,
            timeout_ms=int(timeout_ms) if timeout_ms is not None else 60_000,
            base_url=(
                str(entry["base_url"])
                if entry.get("base_url") is not None
                else None
            ),
            dimensions=(
                int(entry["dimensions"])
                if entry.get("dimensions") is not None
                else None
            ),
        )
    return routes


def get_route(task_id: str, manifest_path: Path | str | None = None) -> ModelRoute:
    routes = load_routes(manifest_path)
    if task_id not in routes:
        raise KeyError(f"unknown model route: {task_id}")
    return routes[task_id]


def resolve_provider_api_key(provider: str) -> str:
    """Resolve a model provider key from Vibez-specific env first, then legacy."""
    for env_name in PROVIDER_CREDENTIAL_ENVS.get(provider, ()):
        value = os.environ.get(env_name)
        if value:
            return value
    return ""


def validate_route_requirements(manifest_path: Path | str | None = None) -> None:
    for route in load_routes(manifest_path).values():
        if route.provider in PROVIDER_CREDENTIAL_ENVS and not resolve_provider_api_key(
            route.provider
        ):
            preferred_env = PROVIDER_CREDENTIAL_ENVS[route.provider][0]
            raise RuntimeError(f"{preferred_env} is required by model routing")
        if route.provider == "ollama":
            continue


def _normalize_embedding_dimensions(
    vector: list[float],
    dimensions: int | None = None,
) -> list[float]:
    values = [float(value) for value in vector]
    if dimensions is None or dimensions <= 0 or len(values) == dimensions:
        return values
    if len(values) < dimensions:
        raise ValueError(
            f"embedding dimension mismatch: requested {dimensions}, got {len(values)}"
        )
    shortened = values[:dimensions]
    norm = sum(value * value for value in shortened) ** 0.5
    if norm <= 0:
        return shortened
    return [value / norm for value in shortened]


def _ollama_embedding_input_max_chars() -> int:
    raw = os.environ.get("VIBEZ_OLLAMA_EMBEDDING_INPUT_MAX_CHARS", "")
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_OLLAMA_EMBEDDING_INPUT_MAX_CHARS
    if value <= 0:
        return DEFAULT_OLLAMA_EMBEDDING_INPUT_MAX_CHARS
    return max(256, min(value, 8000))


def _normalize_ollama_embedding_inputs(texts: list[str]) -> list[str]:
    max_chars = _ollama_embedding_input_max_chars()
    return [str(text or "")[:max_chars] for text in texts]


def _build_messages(
    *,
    prompt: str | None,
    system: str | None,
    messages: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    if messages:
        return [
            {"role": str(message["role"]), "content": str(message["content"])}
            for message in messages
        ]
    if prompt is None:
        raise ValueError("prompt is required when messages are not supplied")
    payload: list[dict[str, str]] = []
    if system:
        payload.append({"role": "system", "content": system})
    payload.append({"role": "user", "content": prompt})
    return payload


def _usage_dict(usage: Any) -> dict[str, int]:
    if usage is None:
        return {"input_tokens": 0, "output_tokens": 0}
    return {
        "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
        "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
    }


def _parse_json_output(raw: str) -> Any:
    text = raw.strip()
    fenced = text.startswith("```") and text.endswith("```")
    if fenced:
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return json.loads(text)


def _run_anthropic(
    route: ModelRoute,
    *,
    prompt: str | None,
    system: str | None,
    messages: list[dict[str, str]] | None,
) -> dict[str, Any]:
    import anthropic

    payload = _build_messages(prompt=prompt, system=None, messages=messages)
    with anthropic.Anthropic(api_key=resolve_provider_api_key("anthropic")) as client:
        response = client.messages.create(
            model=route.model,
            max_tokens=route.max_tokens,
            system=system,
            messages=payload,
        )
    text = "\n".join(
        block.text.strip()
        for block in getattr(response, "content", []) or []
        if getattr(block, "text", None)
    ).strip()
    return {
        "text": text,
        "usage": _usage_dict(getattr(response, "usage", None)),
    }


def _run_openai(
    route: ModelRoute,
    *,
    prompt: str | None,
    system: str | None,
    messages: list[dict[str, str]] | None,
) -> dict[str, Any]:
    from openai import OpenAI

    payload = _build_messages(prompt=prompt, system=system, messages=messages)
    client = OpenAI(
        api_key=resolve_provider_api_key("openai"),
        timeout=max(route.timeout_ms / 1000, 1),
    )
    response = client.responses.create(
        model=route.model,
        input=payload,
        max_output_tokens=route.max_tokens,
        temperature=route.temperature,
    )
    return {
        "text": getattr(response, "output_text", "") or "",
        "usage": _usage_dict(getattr(response, "usage", None)),
    }


def _embed_openai(
    route: ModelRoute,
    *,
    texts: list[str],
    dimensions: int | None = None,
) -> list[list[float]]:
    from openai import OpenAI

    client = OpenAI(
        api_key=resolve_provider_api_key("openai"),
        timeout=max(route.timeout_ms / 1000, 1),
    )
    kwargs: dict[str, Any] = {
        "model": route.model,
        "input": texts,
        "encoding_format": "float",
    }
    resolved_dimensions = dimensions or route.dimensions
    if resolved_dimensions:
        kwargs["dimensions"] = resolved_dimensions
    response = client.embeddings.create(**kwargs)
    return [
        _normalize_embedding_dimensions(list(item.embedding), resolved_dimensions)
        for item in response.data
    ]


def _embed_ollama(
    route: ModelRoute,
    *,
    texts: list[str],
    dimensions: int | None = None,
) -> list[list[float]]:
    base_url = route.base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434"
    response = httpx.post(
        f"{base_url.rstrip('/')}/api/embed",
        json={
            "model": route.model,
            "input": _normalize_ollama_embedding_inputs(texts),
            "truncate": True,
        },
        timeout=max(route.timeout_ms / 1000, 1),
    )
    response.raise_for_status()
    data = response.json()
    embeddings = data.get("embeddings") or data.get("embedding") or []
    if embeddings and isinstance(embeddings[0], (int, float)):
        embeddings = [embeddings]
    return [
        _normalize_embedding_dimensions(list(vector), dimensions or route.dimensions)
        for vector in embeddings
    ]


def _run_openrouter(
    route: ModelRoute,
    *,
    prompt: str | None,
    system: str | None,
    messages: list[dict[str, str]] | None,
) -> dict[str, Any]:
    from openai import OpenAI

    payload = _build_messages(prompt=prompt, system=system, messages=messages)
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=resolve_provider_api_key("openrouter"),
        timeout=max(route.timeout_ms / 1000, 1),
    )
    response = client.chat.completions.create(
        model=route.model,
        messages=payload,
        max_tokens=route.max_tokens,
        temperature=route.temperature,
    )
    choice = response.choices[0] if response.choices else None
    return {
        "text": (choice.message.content or "") if choice else "",
        "usage": _usage_dict(getattr(response, "usage", None)),
    }


def _run_ollama(
    route: ModelRoute,
    *,
    prompt: str | None,
    system: str | None,
    messages: list[dict[str, str]] | None,
) -> dict[str, Any]:
    payload = _build_messages(prompt=prompt, system=system, messages=messages)
    base_url = route.base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434"
    endpoint = f"{base_url.rstrip('/')}/api/chat"
    response = httpx.post(
        endpoint,
        json={
            "model": route.model,
            "messages": payload,
            "stream": False,
            "options": {
                "temperature": route.temperature,
                "num_predict": route.max_tokens,
            },
            "format": "json" if route.mode == "json" else None,
        },
        timeout=max(route.timeout_ms / 1000, 1),
    )
    response.raise_for_status()
    data = response.json()
    return {
        "text": data.get("message", {}).get("content", "") or "",
        "usage": {
            "input_tokens": int(data.get("prompt_eval_count", 0) or 0),
            "output_tokens": int(data.get("eval_count", 0) or 0),
        },
    }


def generate_text(
    task_id: str,
    *,
    prompt: str | None = None,
    system: str | None = None,
    messages: list[dict[str, str]] | None = None,
    manifest_path: Path | str | None = None,
) -> dict[str, Any]:
    route = get_route(task_id, manifest_path)
    if route.provider == "anthropic":
        result = _run_anthropic(route, prompt=prompt, system=system, messages=messages)
    elif route.provider == "openai":
        result = _run_openai(route, prompt=prompt, system=system, messages=messages)
    elif route.provider == "openrouter":
        result = _run_openrouter(route, prompt=prompt, system=system, messages=messages)
    elif route.provider == "ollama":
        result = _run_ollama(route, prompt=prompt, system=system, messages=messages)
    else:
        raise ValueError(f"unsupported model provider: {route.provider}")
    return {
        **result,
        "provider": route.provider,
        "model": route.model,
    }


def generate_json(
    task_id: str,
    *,
    prompt: str | None = None,
    system: str | None = None,
    messages: list[dict[str, str]] | None = None,
    manifest_path: Path | str | None = None,
) -> dict[str, Any]:
    result = generate_text(
        task_id,
        prompt=prompt,
        system=system,
        messages=messages,
        manifest_path=manifest_path,
    )
    return {
        **result,
        "parsed": _parse_json_output(result["text"]),
    }


def embed_texts(
    task_id: str,
    texts: list[str],
    *,
    dimensions: int | None = None,
    manifest_path: Path | str | None = None,
) -> list[list[float]]:
    route = get_route(task_id, manifest_path)
    if route.mode != "embedding":
        raise ValueError(f"task {task_id} is not an embedding route")
    if route.provider == "openai":
        return _embed_openai(route, texts=texts, dimensions=dimensions)
    if route.provider == "ollama":
        return _embed_ollama(route, texts=texts, dimensions=dimensions)
    raise ValueError(f"unsupported embedding provider: {route.provider}")


def embed_text(
    task_id: str,
    text: str,
    *,
    dimensions: int | None = None,
    manifest_path: Path | str | None = None,
) -> list[float]:
    vectors = embed_texts(
        task_id,
        [text],
        dimensions=dimensions,
        manifest_path=manifest_path,
    )
    return vectors[0] if vectors else []
