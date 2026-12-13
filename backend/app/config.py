import os
from urllib.parse import quote_plus, urlparse
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
import json

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "GARANT.AI API"
    APP_ENV: str = os.getenv("APP_ENV", "development")

    DATABASE_URL: str | None = None
    POSTGRES_HOST: str = "db"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "garant_db"
    POSTGRES_USER: str = "garant_user"
    POSTGRES_PASSWORD: str = "garant_password"

    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "change-me-in-production-secret-key")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))

    CURRENT_POLICY_VERSION: str = os.getenv("CURRENT_POLICY_VERSION", "1.0-LOI-09-08-RGPD")

    @model_validator(mode="after")
    def resolve_database_url(self) -> "Settings":
        if self.DATABASE_URL:
            url = self.DATABASE_URL.strip()
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+psycopg2://", 1)
            elif url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
            self.DATABASE_URL = url
            return self

        user = quote_plus(self.POSTGRES_USER)
        password = quote_plus(self.POSTGRES_PASSWORD)
        self.DATABASE_URL = (
            f"postgresql+psycopg2://{user}:{password}@"
            f"{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )
        return self

settings = Settings()

parsed = urlparse(settings.DATABASE_URL)
print(f"DB_HOST_RESOLVED={parsed.hostname} DB_NAME={parsed.path.lstrip('/')}")
safe_dump = {
    k: ("***" if "PASSWORD" in k or "SECRET" in k or "DATABASE_URL" in k else v)
    for k, v in settings.model_dump().items()
}
print("SETTINGS_DUMP=", json.dumps(safe_dump, default=str))
print("ENV_HAS_DATABASE_URL=", bool(os.getenv("DATABASE_URL")))
print("ENV_POSTGRES_HOST=", os.getenv("POSTGRES_HOST"))
print("ENV_POSTGRES_DB=", os.getenv("POSTGRES_DB"))