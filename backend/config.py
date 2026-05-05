from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # LLM
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-4-5"
    embedding_model: str = "text-embedding-3-small"

    # Vector DB
    chroma_persist_dir: str = "./data/chroma"
    chroma_collection_name: str = "agent_memory"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    use_redis: bool = False

    # Agent
    max_iterations: int = 10
    agent_timeout: int = 120
    max_tokens: int = 4096

    # Files
    upload_dir: str = "./data/uploads"
    max_file_size_mb: int = 50
    allowed_extensions: List[str] = [".pdf", ".txt", ".csv", ".json", ".docx", ".md"]

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: List[str] = ["http://localhost:3000", "http://localhost:5173"]
    debug: bool = True

    # Security
    api_secret_key: str = ""
    rate_limit_per_minute: int = 20
    rate_limit_chat: str = "10/minute"
    rate_limit_upload: str = "5/minute"
    disable_python_tool: bool = False
    disable_browser_tool: bool = False

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
