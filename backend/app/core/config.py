"""OpsNexa Era Backend Configuration."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "OpsNexa Era"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Security
    JWT_SECRET_KEY: str = "opsnexa-dev-secret-change-in-production-32bytes-min!"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    RATE_LIMIT_PER_MINUTE: int = 180
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # Database (PostgreSQL+pgvector in production / Docker; SQLite fallback for local dev)
    DATABASE_URL: str = "sqlite:///./opsnexa.db"

    # Gemini API (reads GEMINI_API_KEY or GOOGLE_API_KEY from environment)
    GEMINI_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    ENABLE_LIVE_GEMINI: bool = False

    # IRYS Integration
    IRYS_MODE: str = "local_blackboard_verifiable"
    IRYS_PRIVATE_KEY: str = ""
    IRYS_UPLOADER_URL: str = "https://devnet.irys.xyz"
    IRYS_GATEWAY_URL: str = "https://gateway.irys.xyz"
    IRYS_NETWORK: str = "devnet"
    IRYS_ENABLE_EXTERNAL_UPLOAD: bool = False

    # GitHub Integration
    GITHUB_TOKEN: str = ""
    GITHUB_API_URL: str = "https://api.github.com"
    GITHUB_DEFAULT_ORG: str = "opsnexa-demo"

    # GitLab Public OSS Issues Integration (no token required for public repos)
    GITLAB_API_URL: str = "https://gitlab.com/api/v4"
    GITLAB_TOKEN: str = ""

    # Jira Service Management Integration
    JIRA_BASE_URL: str = ""
    JIRA_EMAIL: str = ""
    JIRA_API_TOKEN: str = ""
    JIRA_PROJECT_KEY: str = "OPS"

    # ServiceNow (interface-only until live instance tested)
    SERVICENOW_INSTANCE_URL: str = ""
    SERVICENOW_USERNAME: str = ""
    SERVICENOW_PASSWORD: str = ""

    # Notification Webhook (optional)
    NOTIFICATION_WEBHOOK_URL: str = ""

    # Autonomy / Policy Thresholds
    AUTO_TICKET_CONFIDENCE_THRESHOLD: float = 0.72
    AUTO_ASSIGN_OWNERSHIP_THRESHOLD: float = 0.75
    DUPLICATE_SIMILARITY_THRESHOLD: float = 0.50

    @property
    def effective_gemini_key(self) -> str:
        return self.GEMINI_API_KEY or self.GOOGLE_API_KEY

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql") or self.DATABASE_URL.startswith("postgres")


@lru_cache
def get_settings() -> Settings:
    return Settings()
