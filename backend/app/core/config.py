from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация приложения из переменных окружения (.env)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Основное
    app_name: str = "Atlas Task Tracker"
    environment: str = "development"

    # База данных
    database_url: str = "postgresql+psycopg://atlas:atlas@localhost:5432/atlas"

    # JWT для веб-сессий людей
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60 * 12  # 12 часов

    # Мастер-ключ envelope-шифрования Vault.
    # 32 байта в base64 (urlsafe). Сгенерировать: python -m app.core.crypto keygen
    vault_master_key: str = ""

    # CORS для фронтенда
    cors_origins: list[str] = ["http://localhost:5173"]

    # Префикс API-токенов (для распознавания при отображении)
    api_token_prefix: str = "atk"

    # Каталог хранения вложений (в Docker — том)
    attachments_dir: str = "./attachments"
    max_attachment_mb: int = 25


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
