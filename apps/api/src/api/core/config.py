from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Gilani API"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False

    database_url: str
    database_migration_url: str
    redis_url: str


# Pydantic loads the required settings fields from the environment at runtime.
settings = Settings()  # pyright: ignore[reportCallIssue]
