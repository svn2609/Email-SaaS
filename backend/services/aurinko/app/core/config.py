# app/core/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

load_dotenv(dotenv_path=".env")

class Settings(BaseSettings):
    # Pydantic v2 config
    model_config = SettingsConfigDict(
        extra="allow",  # we don't need env_file now, dotenv handled it
    )

    APP_NAME: str = "Aurinko Micro Service"
    DEBUG: bool = True

    ROOT_PATH: str = ""

    # DB connection / Prisma stuff / secrets
    DATABASE_URL: str | None = None

    # (optional) if you want to use these later, you can uncomment/add:
    # CLERK_SECRET_KEY: str | None = None
    # OPENAI_API_KEY: str | None = None
    AURINKO_CLIENT_ID: str | None = None
    AURINKO_CLIENT_SECRET: str | None = None
    AURINKO_SIGNING_SECRET: str | None = None
    INITIAL_EMAIL_SYNC_SERVICE_URL: str | None = None

    # ...

settings = Settings()