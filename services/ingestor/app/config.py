from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str
    env_profile: str
    log_level: str = "INFO"
    service_name: str = "ingestor"
    engine_base_url: str = "http://engine:8000"
    allowed_symbol: str = "MES1!"


settings = Settings()
