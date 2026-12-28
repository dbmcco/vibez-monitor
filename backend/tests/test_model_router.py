import json
from pathlib import Path

import pytest

from vibez.model_router import (
    ModelRoute,
    embed_texts,
    generate_text,
    get_route,
    load_routes,
    resolve_provider_api_key,
    validate_route_requirements,
)

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_TASK_IDS = {
    "embedding.semantic",
    "classification.inline",
    "classification.backfill",
    "synthesis.daily",
    "wisdom.extract",
    "wisdom.summarize",
    "links.author_enrichment",
    "chat.interactive",
    "dashboard.catchup",
    "dashboard.topic_analysis",
    "dashboard.wisdom_enhance",
    "dashboard.contributions",
}


def test_load_routes_reads_shared_manifest(tmp_path: Path):
    manifest = tmp_path / "model-routing.json"
    manifest.write_text(
        json.dumps(
            {
                "version": 1,
                "routes": {
                    "classification.inline": {
                        "provider": "openai",
                        "model": "gpt-5-mini",
                        "mode": "json",
                        "max_tokens": 256,
                        "temperature": 0.1,
                        "timeout_ms": 30000,
                    },
                    "embedding.semantic": {
                        "provider": "openai",
                        "model": "text-embedding-3-small",
                        "mode": "embedding",
                        "max_tokens": 0,
                        "temperature": 0,
                        "timeout_ms": 30000,
                        "dimensions": 256,
                    }
                },
            }
        )
    )

    routes = load_routes(manifest)

    assert routes["classification.inline"] == ModelRoute(
        provider="openai",
        model="gpt-5-mini",
        mode="json",
        max_tokens=256,
        temperature=0.1,
        timeout_ms=30000,
        base_url=None,
        dimensions=None,
    )
    assert routes["embedding.semantic"] == ModelRoute(
        provider="openai",
        model="text-embedding-3-small",
        mode="embedding",
        max_tokens=0,
        temperature=0,
        timeout_ms=30000,
        base_url=None,
        dimensions=256,
    )


def test_get_route_raises_for_unknown_task(tmp_path: Path):
    manifest = tmp_path / "model-routing.json"
    manifest.write_text('{"version":1,"routes":{}}')

    with pytest.raises(KeyError, match="unknown model route: chat.interactive"):
        get_route("chat.interactive", manifest)


def test_validate_route_requirements_only_requires_used_provider_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    manifest = tmp_path / "model-routing.json"
    manifest.write_text(
        json.dumps(
            {
                "version": 1,
                "routes": {
                    "classification.inline": {
                        "provider": "openai",
                        "model": "gpt-5-mini",
                        "mode": "json",
                        "max_tokens": 256,
                        "temperature": 0.1,
                        "timeout_ms": 30000,
                    },
                    "embedding.semantic": {
                        "provider": "openai",
                        "model": "text-embedding-3-small",
                        "mode": "embedding",
                        "max_tokens": 0,
                        "temperature": 0,
                        "timeout_ms": 30000,
                        "dimensions": 256,
                    }
                },
            }
        )
    )
    monkeypatch.delenv("VIBEZ_ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("VIBEZ_OPENAI_API_KEY", "vibez-openai-test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "legacy-openai-test-key")

    validate_route_requirements(manifest)


def test_resolve_provider_api_key_prefers_vibez_alias(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VIBEZ_OPENAI_API_KEY", "vibez-openai-test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "legacy-openai-test-key")

    assert resolve_provider_api_key("openai") == "vibez-openai-test-key"


def test_resolve_provider_api_key_falls_back_to_legacy(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VIBEZ_OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "legacy-openrouter-test-key")

    assert resolve_provider_api_key("openrouter") == "legacy-openrouter-test-key"


def test_shared_manifest_contains_required_task_routes():
    routes = load_routes(ROOT / "config" / "model-routing.json")

    assert REQUIRED_TASK_IDS.issubset(routes)
    for task_id in REQUIRED_TASK_IDS:
        route = routes[task_id]
        assert route.provider, f"{task_id} resolved without a provider"
        assert route.model, f"{task_id} resolved without a model"
        assert route.mode in ("text", "json", "embedding"), f"{task_id} has no mode"


def test_ollama_text_route_defaults_to_localhost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    manifest = tmp_path / "model-routing.json"
    manifest.write_text(
        json.dumps(
            {
                "version": 1,
                "routes": {
                    "classification.inline": {
                        "provider": "ollama",
                        "model": "qwen2.5:3b",
                        "mode": "json",
                        "max_tokens": 256,
                        "temperature": 0.1,
                        "timeout_ms": 30000,
                    },
                },
            }
        )
    )
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    captured: dict[str, object] = {}

    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "message": {"content": "{}"},
                "prompt_eval_count": 1,
                "eval_count": 1,
            }

    def fake_post(url: str, **kwargs: object) -> Response:
        captured["url"] = url
        captured["json"] = kwargs.get("json")
        return Response()

    monkeypatch.setattr("vibez.model_router.httpx.post", fake_post)

    generate_text("classification.inline", prompt="classify", manifest_path=manifest)

    assert captured["url"] == "http://localhost:11434/api/chat"


def test_ollama_embedding_route_caps_input_length(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    manifest = tmp_path / "model-routing.json"
    manifest.write_text(
        json.dumps(
            {
                "version": 1,
                "routes": {
                    "embedding.semantic": {
                        "provider": "ollama",
                        "model": "mxbai-embed-large:latest",
                        "mode": "embedding",
                        "max_tokens": 0,
                        "temperature": 0,
                        "timeout_ms": 30000,
                        "dimensions": 64,
                    },
                },
            }
        )
    )
    captured: dict[str, object] = {}

    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {"embeddings": [[0.25] * 64]}

    def fake_post(url: str, **kwargs: object) -> Response:
        captured["url"] = url
        captured["json"] = kwargs.get("json")
        return Response()

    monkeypatch.setattr("vibez.model_router.httpx.post", fake_post)

    embed_texts(
        "embedding.semantic",
        ["x" * 20_000],
        dimensions=64,
        manifest_path=manifest,
    )

    payload = captured["json"]
    assert isinstance(payload, dict)
    assert payload["truncate"] is True
    assert len(payload["input"][0]) <= 1600


def test_load_routes_resolves_registry_route_entries(tmp_path: Path):
    manifest = tmp_path / "model-routing.json"
    manifest.write_text(
        json.dumps(
            {
                "version": 1,
                "routes": {
                    "classification.inline": {
                        "registry_route": "test.classifier",
                    },
                    "embedding.semantic": {
                        "registry_route": "test.embedding",
                        "dimensions": 256,
                    },
                },
            }
        )
    )
    registry = tmp_path / "registry-fixture"
    fixture = [
        '[model_routes."test.classifier"]',
        'provider = "openai"',
        'model = "gpt-test"',
        'mode = "json"',
        'max_tokens_default = 128',
        'temperature_default = 0.2',
        'request_timeout_seconds = 12',
        '',
        '[model_routes.test.embedding]',
        'provider = "openai"',
        'model = "embed-test"',
        'mode = "embedding"',
        'surface = "fast"',
        '',
        '[provider_surfaces.fast]',
        'base_url = "https://example.internal/api"',
        'complete_timeout_seconds = 30',
    ]
    registry.write_text(chr(10).join(fixture) + chr(10))

    import os

    old = os.environ.get("VIBEZ_COGNITION_PRESETS_PATH")
    os.environ["VIBEZ_COGNITION_PRESETS_PATH"] = str(registry)
    try:
        routes = load_routes(manifest)
    finally:
        if old is None:
            os.environ.pop("VIBEZ_COGNITION_PRESETS_PATH", None)
        else:
            os.environ["VIBEZ_COGNITION_PRESETS_PATH"] = old

    assert routes["classification.inline"] == ModelRoute(
        provider="openai",
        model="gpt-test",
        mode="json",
        max_tokens=128,
        temperature=0.2,
        timeout_ms=12000,
        base_url=None,
        dimensions=None,
    )
    assert routes["embedding.semantic"] == ModelRoute(
        provider="openai",
        model="embed-test",
        mode="embedding",
        max_tokens=0,
        temperature=0.0,
        timeout_ms=30000,
        base_url="https://example.internal/api",
        dimensions=256,
    )


def test_load_routes_rejects_unknown_registry_route(tmp_path: Path):
    manifest = tmp_path / "model-routing.json"
    manifest.write_text(
        json.dumps(
            {
                "version": 1,
                "routes": {"classification.inline": {"registry_route": "missing.route"}},
            }
        )
    )
    registry = tmp_path / "registry-fixture"
    registry.write_text(
        "[model_routes.other]" + chr(10) + 'provider = "openai"' + chr(10)
    )

    import os

    old = os.environ.get("VIBEZ_COGNITION_PRESETS_PATH")
    os.environ["VIBEZ_COGNITION_PRESETS_PATH"] = str(registry)
    try:
        with pytest.raises(ValueError, match="unknown cognition registry route"):
            load_routes(manifest)
    finally:
        if old is None:
            os.environ.pop("VIBEZ_COGNITION_PRESETS_PATH", None)
        else:
            os.environ["VIBEZ_COGNITION_PRESETS_PATH"] = old
