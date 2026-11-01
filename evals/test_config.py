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
    assert roles["embed"].embedding_dim == 768


def test_app_settings_singleton():
    """Verify singleton get_settings() returns valid settings instance."""
    settings = get_settings()
    assert settings.ollama_base_url.startswith("http")
    assert settings.rate_limit_per_minute == 5
    assert settings.max_agent_steps >= 3


def test_tool_registry_schemas():
    """Verify that ToolRegistry has typed Pydantic schemas and risk classifications."""
    assert len(ToolRegistry.TOOL_SCHEMAS) >= 3
    for tool_name, meta in ToolRegistry.TOOL_SCHEMAS.items():
        assert "schema" in meta
        assert "risk" in meta
        assert meta["risk"] in [ToolRisk.READ_ONLY, ToolRisk.ACTION]


if __name__ == "__main__":
    test_load_model_roles()
    print("test_load_model_roles passed!")
    test_app_settings_singleton()
    print("test_app_settings_singleton passed!")
    test_tool_registry_schemas()
    print("test_tool_registry_schemas passed!")
