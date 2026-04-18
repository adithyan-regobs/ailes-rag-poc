from pydantic_settings import BaseSettings
from pydantic import HttpUrl
from typing import List
import os

class Settings(BaseSettings):
    CLERK_JWKS_URL: HttpUrl = "https://integral-redbird-6.clerk.accounts.dev/.well-known/jwks.json"
    CLERK_JWT_AUDIENCE: str = "integral-redbird-6.clerk.accounts.dev"
    CLERK_ISSUER: HttpUrl = "https://integral-redbird-6.clerk.accounts.dev"
    CLERK_SECRET_KEY: str
    CLERK_FRONTEND_API: HttpUrl
    AUTHORIZED_PARTIES: str

    DATABASE_URL: str = os.getenv(
          "DATABASE_URL",
          "postgresql://user:password@localhost:5432/ailes_db"
    )

    # Local database configuration
    LOCAL_DB_USER: str = os.getenv("LOCAL_DB_USER", "postgres")
    LOCAL_DB_PASSWORD: str = os.getenv("LOCAL_DB_PASSWORD", "")
    LOCAL_DB_NAME: str = os.getenv("LOCAL_DB_NAME", "ailes_db")
    LOCAL_DB_HOST: str = os.getenv("LOCAL_DB_HOST", "localhost")
    LOCAL_DB_PORT: str = os.getenv("LOCAL_DB_PORT", "5432")

    # Cloud SQL configuration
    CLOUD_SQL_DB_USER: str = os.getenv("CLOUD_SQL_DB_USER", "postgres")
    CLOUD_SQL_DB_PASSWORD: str = os.getenv("CLOUD_SQL_DB_PASSWORD", "")
    CLOUD_SQL_DB_NAME: str = os.getenv("CLOUD_SQL_DB_NAME", "ailes_db")
    CLOUD_SQL_DB_HOST: str = os.getenv("CLOUD_SQL_DB_HOST", "")
    CLOUD_SQL_CONNECTION_NAME: str = os.getenv("CLOUD_SQL_CONNECTION_NAME", "")

    # Vertex AI Custom VLLM Configuration
    GOOGLE_CLOUD_PROJECT: str = os.getenv("GOOGLE_CLOUD_PROJECT", "246450658932")
    VERTEX_AI_LOCATION: str = os.getenv("VERTEX_AI_LOCATION", "europe-west2")
    VERTEX_AI_ENDPOINT_ID: str = os.getenv("VERTEX_AI_ENDPOINT_ID", "1538291534049312768")
    VERTEX_AI_MODEL_NAME: str = os.getenv("VERTEX_AI_MODEL_NAME", "custom-model")

    # Email Configuration
    SMTP_EMAIL: str = os.getenv("SMTP_EMAIL", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "")

    # Prompts Configuration
    PROMPTS_GCS_BUCKET: str = os.getenv("PROMPTS_GCS_BUCKET", "ailes-prompts-config")
    PROMPTS_GCS_FILE: str = os.getenv("PROMPTS_GCS_FILE", "prompts.yaml")
    PROMPTS_CACHE_DURATION: int = int(os.getenv("PROMPTS_CACHE_DURATION", "300"))  # 5 minutes

    # KMS Configuration
    KMS_PROJECT_ID: str = os.getenv("KMS_PROJECT_ID", "ailes-tech")
    KMS_LOCATION: str = os.getenv("KMS_LOCATION", "global")
    KMS_KEY_RING: str = os.getenv("KMS_KEY_RING", "winuyar-ailes-keyring")
    KMS_KEY_NAME: str = os.getenv("KMS_KEY_NAME", "database-encryption-key")

    # Langfuse Configuration
    LANGFUSE_SECRET_KEY: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    LANGFUSE_PUBLIC_KEY: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    LANGFUSE_HOST: str = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
    LANGFUSE_BASE_URL: str = os.getenv("LANGFUSE_BASE_URL", "")

    # RAG Configuration - Qdrant
    QDRANT_URL: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    QDRANT_API_KEY: str = os.getenv("QDRANT_API_KEY", "")
    QDRANT_COLLECTION_NAME: str = os.getenv("QDRANT_COLLECTION_NAME", "legal_documents")

    # RAG Configuration - Embedding & Reranker Models
    BGE_MODEL_NAME: str = os.getenv("BGE_MODEL_NAME", "BAAI/bge-large-en-v1.5")
    RERANKER_MODEL_NAME: str = os.getenv("RERANKER_MODEL_NAME", "cross-encoder/ms-marco-MiniLM-L-12-v2")
    BM25_PKL_PATH: str = os.getenv("BM25_PKL_PATH", "data/bm25_vocab.pkl")

    # RAG Configuration - Tuning Parameters
    RAG_TOP_K_RETRIEVAL: int = int(os.getenv("RAG_TOP_K_RETRIEVAL", "100"))
    RAG_TOP_K_RERANK: int = int(os.getenv("RAG_TOP_K_RERANK", "15"))
    RAG_RRF_K: int = int(os.getenv("RAG_RRF_K", "60"))
    RAG_ENABLED: bool = os.getenv("RAG_ENABLED", "true").lower() == "true"

    @property
    def kms_key_path(self) -> str:
        return f"projects/{self.KMS_PROJECT_ID}/locations/{self.KMS_LOCATION}/keyRings/{self.KMS_KEY_RING}/cryptoKeys/{self.KMS_KEY_NAME}"

    @property
    def database_url(self) -> str:
        """Build database URL from components or use DATABASE_URL 
        directly"""
        if self.DATABASE_URL != "postgresql://user:password@localhost:5432/ailes_db":
            return self.DATABASE_URL

        # For local development, use local database config
        return f"postgresql://{self.LOCAL_DB_USER}:{self.LOCAL_DB_PASSWORD}@{self.LOCAL_DB_HOST}:{self.LOCAL_DB_PORT}/{self.LOCAL_DB_NAME}"
    
    class Config:
        env_file = ".env"

    def authorized_parties(self) -> List[str]:
        return [url.strip() for url in self.AUTHORIZED_PARTIES.split(",")]

settings = Settings()