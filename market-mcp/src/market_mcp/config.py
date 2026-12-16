from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATA_FILE = (
    Path(__file__).resolve().parents[2] / "data" / "market_prices.csv"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="MARKET_",
        extra="ignore",
    )

    data_file: Path = DEFAULT_DATA_FILE


@lru_cache
def get_settings() -> Settings:
    return Settings()