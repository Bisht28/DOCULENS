from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "DocuLens"
    APP_VERSION: str = "1.0.0"

    DATABASE_URL: str = f"sqlite+aiosqlite:///{BASE_DIR / 'doculens.db'}"
    SQL_ECHO: bool = False

    UPLOAD_DIR: str = str(BASE_DIR / "uploads")
    CHROMA_DB_DIR: str = str(BASE_DIR / "chroma_db")

    # Multilingual retrieval model. Measured on a German regulations PDF with
    # German and English questions, bge-m3 found the right passage for 24/24
    # questions where multilingual-e5-small managed 16-20.
    EMBEDDING_MODEL: str = "BAAI/bge-m3"

    # Chunk sizes are in characters. Smaller chunks keep each one about a
    # single point, which retrieves better; the chunk after each hit is added
    # back when building the LLM context.
    CHUNK_SIZE: int = 600
    CHUNK_OVERLAP: int = 100
    TOP_K: int = 6
    # If the documents being asked about are together shorter than this, the
    # model gets their whole text instead of only the top-k chunks. That lets
    # it answer broad questions ("what is this about?") that no single chunk
    # matches well.
    FULL_CONTEXT_CHARS: int = 12000

    LLM_PROVIDER: str = "ollama"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3"
    LLM_TIMEOUT_SECONDS: float = 120.0
    # Ollama defaults to a small context window and silently drops what does not fit.
    OLLAMA_NUM_CTX: int = 8192

    MAX_UPLOAD_SIZE_MB: int = 50

    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Bump when text extraction or chunking changes in a way that makes
    # existing indexes stale.
    INDEX_VERSION: int = 2

    @property
    def chroma_collection(self) -> str:
        """Collection name tied to how chunks were made, so changing any of
        these settings starts a fresh index instead of mixing incompatible ones."""
        model = "".join(c if c.isalnum() else "-" for c in self.EMBEDDING_MODEL.split("/")[-1])
        return f"chunks-{model}-{self.CHUNK_SIZE}-{self.CHUNK_OVERLAP}-v{self.INDEX_VERSION}"[:63]


settings = Settings()
