from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str
    app_version: str
    environment: str
    debug: bool = False

    # Database & Cache (loaded from .env / environment)
    database_url: str
    database_migration_url: str
    redis_url: str

    # CORS (loaded from .env / environment)
    allowed_origins: list[str] = Field(default_factory=list)

    # Provider-neutral OIDC / JWT verification (loaded from .env / environment)
    auth_issuer: str = ""
    auth_audience: str = ""
    auth_jwks_url: str = ""
    auth_jwt_secret: str = ""

    # Provider-neutral Object Storage (loaded from .env / environment)
    storage_provider: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    s3_bucket: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""

    # Provider-neutral LLM (loaded from .env / environment)
    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # External tool integrations (all optional — gracefully disabled if unset)
    judge0_api_key: str = ""  # Code execution sandbox (evaluateCode tool)
    tavily_api_key: str = ""  # Web search (searchWeb tool)


# Pydantic loads required settings fields from the environment at runtime.
settings = Settings()  # pyright: ignore[reportCallIssue]
