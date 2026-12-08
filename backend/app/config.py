"""Application configuration loaded from environment / backend/.env file."""
from __future__ import annotations

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ...fields unchanged (see below)

    # --- Azure AD service principal (Microsoft Graph + Power BI) ---
    azure_tenant_id: str = ""
    azure_client_id: str = ""
    azure_client_secret: str = ""

    # --- SharePoint defaults (optional; can also be chosen in the UI) ---
    sharepoint_site: str = ""  # default site name / search term
    sharepoint_auto_sync_minutes: int = 0  # 0 = manual sync only

    # --- Power BI defaults (optional) ---
    powerbi_workspace_id: str = ""

    # --- Knowledge base ---
    knowledge_dir: Path = BACKEND_DIR / "knowledge"
    max_file_mb: int = 200

    # --- LLM provider: offline | azure_openai | openai | anthropic | yuxor | ollama ---
    llm_provider: str = "offline"
    llm_temperature: float = 0.3

    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_deployment: str = ""
    azure_openai_api_version: str = "2024-10-21"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"

    chatui_yuxor_token: str = ""
    yuxor_model: str = "claude-opus-5-5"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    # --- Single sign-on (OIDC sign-in with Microsoft Entra ID) ---
    auth_required: bool = False  # AUTH_REQUIRED=true -> /api + /ws need a signed-in session
    session_max_hours: int = 12  # session cookie lifetime

    # --- Internals ---
    data_dir: Path = BACKEND_DIR / "data"
    watcher_debounce_seconds: float = 2.0
    poll_interval_seconds: float = 4.0

    @property
    def authority(self) -> str:
        """Azure AD endpoint base - OAuth v2.0 endpoints live under /oauth2/v2.0."""
        return f"https://login.microsoftonline.com/{self.azure_tenant_id}"

    @property
    def issuer(self) -> str:
        """Expected issuer (iss) claim on ID tokens from this tenant."""
        return f"{self.authority}/v2.0"

    @field_validator("knowledge_dir", mode="before")
    @classmethod
    def _default_knowledge_dir(cls, v: object) -> object:
        # Treat empty/blank env values ("KNOWLEDGE_DIR=") as "use the default".
        if v is None or (isinstance(v, str) and not v.strip()):
            return BACKEND_DIR / "knowledge"
        return v

    @property
    def db_path(self) -> Path:
        return self.data_dir / "chatui.db"

    @property
    def sharepoint_cache_dir(self) -> Path:
        return self.data_dir / "sharepoint_cache"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.knowledge_dir, self.sharepoint_cache_dir):
            p.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
