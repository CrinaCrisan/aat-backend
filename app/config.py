from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    # origini suplimentare pentru CORS, separate prin virgulă (ex. URL-ul frontend-ului)
    CORS_ORIGINS: str = ""
    # la pornire: aplică migrările lipsă (alembic upgrade head)
    AUTO_MIGRATE: bool = True
    # la pornire: dacă baza nu are niciun utilizator, încarcă datele demo
    SEED_IF_EMPTY: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
