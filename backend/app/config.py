from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    data_dir: Path = ROOT / "data"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"
    mock_port: int = 4010
    mock_host: str = "127.0.0.1"
    app_origin: str = "http://127.0.0.1:8000"
    node_binary: str = "node"
    max_repairs: int = 2
    provider_timeout_seconds: int = 60
    mock_ttl_seconds: int = 3600


settings = Settings()
