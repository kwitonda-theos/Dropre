from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ml_service_url: str = "http://localhost:8001"
    database_url: str = "postgresql+psycopg://dropre:dropre@localhost:5432/dropre"
    cors_origins: list[str] = ["http://localhost:3000"]


settings = Settings()
