from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: str = "azure"

    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_chat_deployment: str = "gpt-4o-mini"
    azure_openai_embedding_deployment: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    azure_search_endpoint: str = ""
    azure_search_api_key: str = ""
    azure_search_index: str = "agro-knowledge"

    azure_content_safety_endpoint: str = ""
    azure_content_safety_key: str = ""

    prices_db_path: str = "data/prices.db"
    telemetry_db_path: str = "data/telemetry.db"

    chunk_size: int = 800
    chunk_overlap: int = 120
    top_k: int = 4
    max_tool_rounds: int = 4

    input_cost_per_1k: float = 0.00015
    output_cost_per_1k: float = 0.0006


@lru_cache
def get_settings() -> Settings:
    return Settings()
