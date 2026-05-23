from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    secret_key: str = "una_clave_secreta_muy_segura_de_al_menos_32_caracteres!"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 horas

    db_server: str = "191.96.31.4"
    db_name: str = "crm_clinica"
    db_user: str = "crm_user"
    db_password: str = ""

    cors_origins: list[str] = ["*"]

    app_name: str = "API Clínica"
    app_version: str = "1.0.0"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
