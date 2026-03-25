from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Required — no default means ValidationError if absent
    database_url: str
    env_profile: str  # dev | test | shadow | live

    # Optional with defaults
    log_level: str = "INFO"
    service_name: str = "engine"
    alerter_base_url: str = "http://alerter:8000"


# Top-level instantiation — raises ValidationError at container start
settings = Settings()
