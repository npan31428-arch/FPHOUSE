from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    app_name: str = "Universal Video Connect"
    site_name: str = "VIDEO HUB"
    environment: str = "production"
    provider_api_base_url: str = "https://pornapi.sbs/wp-json/video-library/v1"
    provider_site_url: str = "https://pornapi.sbs"
    provider_api_key: str = ""
    embed_app_id: str = ""
    provider_timeout_seconds: float = 20.0
    max_per_page: int = 50
    cache_ttl_seconds: int = 60

settings = Settings()
