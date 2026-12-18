import os
import yaml
from typing import Dict, Any, List, Optional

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

from pydantic import BaseModel, Field, SecretStr, field_validator


class ModelRoleConfig(BaseModel):
    model: str
    fallback_model: Optional[str] = None
    context_window: int = 32768
    temperature: float = 0.2
    supports_tools: bool = True
    embedding_dim: Optional[int] = None


_DEFAULT_ROLES = {
    "chat": {"model": "qwen2.5:7b"},
    "fast": {"model": "llama3.2:3b"},
    "embed": {"model": "nomic-embed-text", "embedding_dim": 768},
    "extract": {"model": "qwen3:4b-instruct"},
}


def load_model_roles(config_path: str = "config/models.yaml") -> Dict[str, ModelRoleConfig]:
    """Model roles from config/models.yaml, the single source of truth for default models (COP-45)."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    yaml_path = os.path.join(base_dir, config_path)
    roles_data: Dict[str, Any] = {}
    if os.path.exists(yaml_path):
        with open(yaml_path, "r") as f:
            roles_data = (yaml.safe_load(f) or {}).get("roles") or {}
    if not roles_data:
        roles_data = _DEFAULT_ROLES
    return {name: ModelRoleConfig(**cfg) for name, cfg in roles_data.items()}


def role_model(role: str) -> str:
    """Default model for a role. OLLAMA_MODEL / OLLAMA_FAST_MODEL / OLLAMA_EMBED_MODEL in .env override it."""
    roles = load_model_roles()
    return roles[role].model if role in roles else _DEFAULT_ROLES[role]["model"]


class CloudProviderConfig(BaseModel):
    """One OpenAI-compatible cloud provider (Groq, OpenRouter) from config/models.yaml."""
    base_url: str
    model: str
    fallback_models: List[str] = Field(default_factory=list)
    first_token_timeout_seconds: float = 10.0
    timeout_seconds: float = 60.0
    max_tokens: int = 1000


class CloudConfig(BaseModel):
    """The `cloud:` block of config/models.yaml. Cloud is off unless turned on."""
    enabled: bool = False
    providers: Dict[str, CloudProviderConfig] = Field(default_factory=dict)
    # F6-02 (COP-7): providers tried in this order when the local model fails or is too slow.
    fallback_order: List[str] = Field(default_factory=lambda: ["groq", "openrouter"])
    # With cloud on, the local model falls back if no first token arrives within this time.
    local_first_token_timeout_seconds: float = 10.0


_DEFAULT_CLOUD = CloudConfig(providers={
    "groq": CloudProviderConfig(base_url="https://api.groq.com/openai/v1", model="openai/gpt-oss-20b"),
    "openrouter": CloudProviderConfig(
        base_url="https://openrouter.ai/api/v1",
        model="nvidia/nemotron-3-ultra-550b-a55b:free",
        fallback_models=["openrouter/free"],
    ),
})


def load_cloud_config(config_path: str = "config/models.yaml") -> CloudConfig:
    """Loads the cloud block from YAML, keeping the R5 defaults for anything missing."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    yaml_path = os.path.join(base_dir, config_path)
    if not os.path.exists(yaml_path):
        return _DEFAULT_CLOUD.model_copy(deep=True)
    with open(yaml_path, "r") as f:
        data = (yaml.safe_load(f) or {}).get("cloud") or {}
    providers = dict(_DEFAULT_CLOUD.providers)
    for name, cfg in (data.get("providers") or {}).items():
        providers[name] = CloudProviderConfig(**cfg)
    extra = {k: data[k] for k in ("fallback_order", "local_first_token_timeout_seconds") if k in data}
    return CloudConfig(enabled=bool(data.get("enabled", False)), providers=providers, **extra)


def cloud_enabled(settings: "AppSettings", cloud: Optional[CloudConfig] = None) -> bool:
    """CLOUD_ENABLED in .env wins; otherwise `cloud.enabled` in config/models.yaml (default off)."""
    if settings.cloud_enabled is not None:
        return settings.cloud_enabled
    return (cloud or load_cloud_config()).enabled


def _env_bool(name: str) -> Optional[bool]:
    value = os.getenv(name, "").strip().lower()
    if not value:
        return None
    return value in ("1", "true", "yes", "on")


def _env_secret(name: str) -> Optional[SecretStr]:
    value = os.getenv(name)
    return SecretStr(value) if value else None


if HAS_PYDANTIC_SETTINGS:
    class AppSettings(BaseSettings):
        """Application settings loaded from .env and config/models.yaml."""

        # Ollama provider settings
        ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
        # Defaults come from `roles:` in config/models.yaml; set these in .env only to override.
        ollama_model: str = Field(default_factory=lambda: role_model("chat"), alias="OLLAMA_MODEL")
        ollama_fast_model: str = Field(default_factory=lambda: role_model("fast"), alias="OLLAMA_FAST_MODEL")
        ollama_embed_model: str = Field(default_factory=lambda: role_model("embed"), alias="OLLAMA_EMBED_MODEL")
        ollama_timeout_seconds: float = Field(default=60.0, alias="OLLAMA_TIMEOUT_SECONDS")

        # Cloud providers (F6-01). Keys are read from .env only and kept as SecretStr,
        # so they never show up in repr() or logs.
        cloud_enabled: Optional[bool] = Field(default=None, alias="CLOUD_ENABLED")
        groq_api_key: Optional[SecretStr] = Field(default=None, alias="GROQ_API_KEY")
        openrouter_api_key: Optional[SecretStr] = Field(default=None, alias="OPENROUTER_API_KEY")

        # Copilot runtime limits
        rate_limit_per_minute: int = Field(default=30, alias="RATE_LIMIT_PER_MINUTE")
        max_agent_steps: int = Field(default=3, alias="MAX_AGENT_STEPS")

        # Versioned prompt paths
        prompt_agent_path: str = "prompts/agent_v4.yaml"
        prompt_system_path: str = "prompts/v1_system.yaml"

        @field_validator("ollama_model", "ollama_fast_model", "ollama_embed_model", mode="before")
        @classmethod
        def _empty_model_means_default(cls, value: Any, info: Any) -> Any:
            if isinstance(value, str) and not value.strip():
                role = {"ollama_model": "chat", "ollama_fast_model": "fast", "ollama_embed_model": "embed"}
                return role_model(role[info.field_name])
            return value

        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            extra="ignore",
            populate_by_name=True
        )

        @classmethod
        def load_model_roles(cls, config_path: str = "config/models.yaml") -> Dict[str, ModelRoleConfig]:
            """Loads and parses model roles from YAML."""
            return load_model_roles(config_path)

else:
    class AppSettings(BaseModel):
        """Fallback AppSettings using standard BaseModel and os.environ."""

        ollama_base_url: str = Field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
        ollama_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_MODEL") or role_model("chat"))
        ollama_fast_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_FAST_MODEL") or role_model("fast"))
        ollama_embed_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_EMBED_MODEL") or role_model("embed"))
        ollama_timeout_seconds: float = Field(default_factory=lambda: float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "60.0")))

        cloud_enabled: Optional[bool] = Field(default_factory=lambda: _env_bool("CLOUD_ENABLED"))
        groq_api_key: Optional[SecretStr] = Field(default_factory=lambda: _env_secret("GROQ_API_KEY"))
        openrouter_api_key: Optional[SecretStr] = Field(default_factory=lambda: _env_secret("OPENROUTER_API_KEY"))

        rate_limit_per_minute: int = Field(default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "30")))
        max_agent_steps: int = Field(default_factory=lambda: int(os.getenv("MAX_AGENT_STEPS", "3")))

        prompt_agent_path: str = "prompts/agent_v4.yaml"
        prompt_system_path: str = "prompts/v1_system.yaml"

        @classmethod
        def load_model_roles(cls, config_path: str = "config/models.yaml") -> Dict[str, ModelRoleConfig]:
            """Loads and parses model roles from YAML."""
            return load_model_roles(config_path)


# Singleton accessor
_settings_instance: Optional[AppSettings] = None

def get_settings() -> AppSettings:
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = AppSettings()
    return _settings_instance
