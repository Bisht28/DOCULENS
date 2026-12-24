from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "DocuLens"
    APP_VERSION: str = "1.0.0"

    SQL_ECHO: bool = False

    # Where the database, index and uploads live. Defaults to the backend
    # folder; a deployment points it at its writable volume.
    DATA_DIR: str = str(BASE_DIR)
    DATABASE_URL: str = ""
    UPLOAD_DIR: str = ""
    CHROMA_DB_DIR: str = ""

    # Multilingual retrieval model. Measured on a German regulations PDF with
    # German and English questions, bge-m3 found the right passage for 24/24
    # questions where multilingual-e5-small managed 16-20.
    EMBEDDING_MODEL: str = "BAAI/bge-m3"

    # "local" runs EMBEDDING_MODEL in-process (needs ~3 GB RAM); "cohere" uses
    # Cohere's API instead, for small hosts. The free trial key needs no card.
    EMBEDDING_PROVIDER: str = "local"
    COHERE_API_KEY: str = ""
    COHERE_EMBEDDING_MODEL: str = "embed-multilingual-v3.0"
    # Smaller language detector, for hosts with little memory.
    LANGUAGE_DETECTION_LOW_MEMORY: bool = False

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

    # Hosted alternative to Ollama, for deployments that cannot run a local
    # model. Set LLM_PROVIDER=groq and GROQ_API_KEY.
    GROQ_API_KEY: str = ""
    # Tried in order; the next is used when one hits its free daily limit.
    GROQ_MODEL: str = "openai/gpt-oss-20b,openai/gpt-oss-120b,qwen/qwen3.8-27b"
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"

    MAX_UPLOAD_SIZE_MB: int = 50

    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    # Extra allowed origins as a regex, e.g. r"https://doculens.*\.vercel\.app"
    # to cover Vercel's preview URLs too.
    CORS_ORIGIN_REGEX: str | None = None

    # Bump when text extraction or chunking changes in a way that makes
    # existing indexes stale.
    INDEX_VERSION: int = 2

    def model_post_init(self, __context) -> None:
        # Keys pasted into a dashboard often carry a trailing newline, which
        # makes them invalid in an HTTP header.
        self.GROQ_API_KEY = self.GROQ_API_KEY.strip()
        self.COHERE_API_KEY = self.COHERE_API_KEY.strip()
        data = Path(self.DATA_DIR)
        if not self.DATABASE_URL:
            self.DATABASE_URL = f"sqlite+aiosqlite:///{data / 'doculens.db'}"
        if not self.UPLOAD_DIR:
            self.UPLOAD_DIR = str(data / "uploads")
        if not self.CHROMA_DB_DIR:
            self.CHROMA_DB_DIR = str(data / "chroma_db")

    @property
    def chroma_collection(self) -> str:
        """Collection name tied to how chunks were made, so changing any of
        these settings starts a fresh index instead of mixing incompatible ones."""
        name = self.COHERE_EMBEDDING_MODEL if self.EMBEDDING_PROVIDER == "cohere" else self.EMBEDDING_MODEL
        model = "".join(c if c.isalnum() else "-" for c in name.split("/")[-1])
        return f"chunks-{model}-{self.CHUNK_SIZE}-{self.CHUNK_OVERLAP}-v{self.INDEX_VERSION}"[:63]


settings = Settings()
