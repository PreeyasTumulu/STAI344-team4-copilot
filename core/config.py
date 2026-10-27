import os
import yaml
from typing import Dict, Any, Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    HAS_PYDANTIC_SETTINGS = True
except ImportError:
    HAS_PYDANTIC_SETTINGS = False

from pydantic import BaseModel, Field


class ModelRoleConfig(BaseModel):
    model: str
    fallback_model: Optional[str] = None
    context_window: int = 32768
    temperature: float = 0.2
    supports_tools: bool = True
    embedding_dim: Optional[int] = None


if HAS_PYDANTIC_SETTINGS:
    class AppSettings(BaseSettings):
        """Application settings loaded from .env and config/models.yaml."""

        # Ollama provider settings
        ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
        ollama_model: str = Field(default="qwen2.5:7b", alias="OLLAMA_MODEL")
        ollama_fast_model: str = Field(default="llama3.2:3b", alias="OLLAMA_FAST_MODEL")
        ollama_embed_model: str = Field(default="nomic-embed-text", alias="OLLAMA_EMBED_MODEL")
        ollama_timeout_seconds: float = Field(default=60.0, alias="OLLAMA_TIMEOUT_SECONDS")

        # Copilot runtime limits
        rate_limit_per_minute: int = Field(default=5, alias="RATE_LIMIT_PER_MINUTE")
        max_agent_steps: int = Field(default=3, alias="MAX_AGENT_STEPS")

        # Versioned prompt paths
        prompt_agent_path: str = "prompts/agent_v1.yaml"
        prompt_system_path: str = "prompts/v1_system.yaml"

        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            extra="ignore",
            populate_by_name=True
        )

        @classmethod
        def load_model_roles(cls, config_path: str = "config/models.yaml") -> Dict[str, ModelRoleConfig]:
            """Loads and parses model roles from YAML."""
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
            yaml_path = os.path.join(base_dir, config_path)
            if not os.path.exists(yaml_path):
                return {
                    "chat": ModelRoleConfig(model="qwen2.5:7b"),
                    "fast": ModelRoleConfig(model="llama3.2:3b"),
                    "embed": ModelRoleConfig(model="nomic-embed-text", embedding_dim=768)
                }
            with open(yaml_path, "r") as f:
                data = yaml.safe_load(f) or {}
                roles_data = data.get("roles", {})
                return {
                    role_name: ModelRoleConfig(**cfg)
                    for role_name, cfg in roles_data.items()
                }

else:
    class AppSettings(BaseModel):
        """Fallback AppSettings using standard BaseModel and os.environ."""

        ollama_base_url: str = Field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
        ollama_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen2.5:7b"))
        ollama_fast_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_FAST_MODEL", "llama3.2:3b"))
        ollama_embed_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"))
        ollama_timeout_seconds: float = Field(default_factory=lambda: float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "60.0")))

        rate_limit_per_minute: int = Field(default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "5")))
        max_agent_steps: int = Field(default_factory=lambda: int(os.getenv("MAX_AGENT_STEPS", "3")))

        prompt_agent_path: str = "prompts/agent_v1.yaml"
        prompt_system_path: str = "prompts/v1_system.yaml"

        @classmethod
        def load_model_roles(cls, config_path: str = "config/models.yaml") -> Dict[str, ModelRoleConfig]:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
            yaml_path = os.path.join(base_dir, config_path)
            if not os.path.exists(yaml_path):
                return {
                    "chat": ModelRoleConfig(model="qwen2.5:7b"),
                    "fast": ModelRoleConfig(model="llama3.2:3b"),
                    "embed": ModelRoleConfig(model="nomic-embed-text", embedding_dim=768)
                }
            with open(yaml_path, "r") as f:
                data = yaml.safe_load(f) or {}
                roles_data = data.get("roles", {})
                return {
                    role_name: ModelRoleConfig(**cfg)
                    for role_name, cfg in roles_data.items()
                }


# Singleton accessor
_settings_instance: Optional[AppSettings] = None

def get_settings() -> AppSettings:
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = AppSettings()
    return _settings_instance
