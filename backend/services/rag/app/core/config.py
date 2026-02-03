# app/core/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Pydantic v2 config
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",   # ignore all the NEXT_PUBLIC_*, CLERK_*, etc.
    )

    APP_NAME: str = "RAG Micro Service"
    DEBUG: bool = True

    ROOT_PATH: str = ""

    # DB connection / Prisma stuff / secrets
    DATABASE_URL: str | None = None

    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str | None = None
    OPENAI_URL: str | None = None
    ORAMA_SERVICE_URL: str | None = None

    # (optional) if you want to use these later, you can uncomment/add:
    # CLERK_SECRET_KEY: str | None = None
    # OPENAI_API_KEY: str | None = None
    # AURINKO_CLIENT_ID: str | None = None
    # ...


settings = Settings()
