from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=API_DIR / ".env", extra="ignore")

    web_origin: str = "http://localhost:3000"
    allowed_hosts: str = "localhost,127.0.0.1"
    database_url: str = f"sqlite:///{API_DIR / 'quill.db'}"
    run_worker: bool = True  # run the worker inside the API. Turn off when it runs on its own.

    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-120b"
    groq_backup_models: str = "qwen/qwen3.8-27b,openai/gpt-oss-20b"  # tried in this order
    cloudflare_account_id: str = ""  # Cloudflare is tried after Groq
    cloudflare_api_token: SecretStr = SecretStr("")
    cloudflare_model: str = "@cf/openai/gpt-oss-120b"
    deepgram_api_key: SecretStr = SecretStr("")

    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    token_keys: SecretStr = SecretStr("")  # newest first, separated by commas

    # The free limits are shared by everyone, so nobody can use them all up.
    ai_calls_per_user_per_day: int = 60
    ai_sorting_per_user_per_day: int = 40  # the rest is kept for talking to Quill
    ai_calls_per_day: int = 5000
    demos_per_hour: int = 100

    @property
    def secure_cookies(self) -> bool:
        return self.web_origin.startswith("https://")

    @property
    def google_enabled(self) -> bool:
        return bool(
            self.google_client_id
            and self.google_client_secret.get_secret_value()
            and self.token_keys.get_secret_value()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
