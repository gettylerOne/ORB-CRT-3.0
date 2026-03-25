from pydantic import model_validator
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
    service_name: str = "alerter"
    telegram_mode: str = "stub"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_stub_fail_attempts: int = 1
    telegram_force_retry_instrument_substring: str = ""

    @model_validator(mode="after")
    def _live_profile_requires_live_telegram(self) -> "Settings":
        if self.env_profile == "live" and self.telegram_mode != "live":
            raise ValueError(
                "env_profile=live requires TELEGRAM_MODE=live; stub delivery is not permitted for live operation"
            )
        if self.telegram_mode == "live" and not self.telegram_bot_token:
            raise ValueError("TELEGRAM_MODE=live requires TELEGRAM_BOT_TOKEN to be set")
        if self.telegram_mode == "live" and not self.telegram_chat_id:
            raise ValueError("TELEGRAM_MODE=live requires TELEGRAM_CHAT_ID to be set")
        return self


settings = Settings()
