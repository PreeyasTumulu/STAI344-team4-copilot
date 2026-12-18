import sys
import os

# Ensure imports work from repo root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.config import AppSettings, get_settings
from core.tools import ToolRegistry, ToolRisk


def test_load_model_roles():
    """Verify that model roles are cleanly loaded from config/models.yaml."""
    roles = AppSettings.load_model_roles()
    assert "chat" in roles
    assert "fast" in roles
    assert "embed" in roles
    assert roles["chat"].model == "qwen2.5:7b"
    assert roles["fast"].model == "llama3.2:3b"
    assert roles["embed"].model == "nomic-embed-text"
    assert roles["extract"].model == "qwen3:4b-instruct"
    assert roles["embed"].embedding_dim == 768


def test_app_settings_singleton():
    """Verify singleton get_settings() returns valid settings instance."""
    settings = get_settings()
    assert settings.ollama_base_url.startswith("http")
    assert settings.rate_limit_per_minute == 30
    assert settings.max_agent_steps >= 3


def test_tool_registry_schemas():
    """Verify that ToolRegistry has typed Pydantic schemas and risk classifications."""
    assert len(ToolRegistry.TOOL_SCHEMAS) >= 3
    for tool_name, meta in ToolRegistry.TOOL_SCHEMAS.items():
        assert "schema" in meta
        assert "risk" in meta
        assert meta["risk"] in [ToolRisk.READ_ONLY, ToolRisk.ACTION]


def _env_example():
    path = os.path.join(os.path.dirname(__file__), "..", ".env.example")
    values = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key] = value.strip()
    return values


def test_env_example_agrees_with_models_yaml():
    """COP-45: .env.example must not pin a model that differs from config/models.yaml."""
    roles = AppSettings.load_model_roles()
    env = _env_example()
    for var, role in [("OLLAMA_MODEL", "chat"), ("OLLAMA_FAST_MODEL", "fast"), ("OLLAMA_EMBED_MODEL", "embed")]:
        assert env.get(var, "") in ("", roles[role].model), f"{var} in .env.example disagrees with roles.{role}"


def test_default_models_come_from_models_yaml(monkeypatch):
    for var in ("OLLAMA_MODEL", "OLLAMA_FAST_MODEL", "OLLAMA_EMBED_MODEL"):
        monkeypatch.delenv(var, raising=False)
    roles = AppSettings.load_model_roles()
    settings = AppSettings(_env_file=None)
    assert settings.ollama_model == roles["chat"].model
    assert settings.ollama_fast_model == roles["fast"].model
    assert settings.ollama_embed_model == roles["embed"].model


def test_empty_model_in_env_falls_back_to_models_yaml(monkeypatch):
    """A copied .env with `OLLAMA_MODEL=` must not send an empty model name to Ollama."""
    monkeypatch.setenv("OLLAMA_MODEL", "")
    settings = AppSettings(_env_file=None)
    assert settings.ollama_model == AppSettings.load_model_roles()["chat"].model


def test_env_overrides_model(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2:3b")
    assert AppSettings(_env_file=None).ollama_model == "llama3.2:3b"


if __name__ == "__main__":
    test_load_model_roles()
    print("test_load_model_roles passed!")
    test_app_settings_singleton()
    print("test_app_settings_singleton passed!")
    test_tool_registry_schemas()
    print("test_tool_registry_schemas passed!")
