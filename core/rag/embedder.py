import time
from core.privacy import egress
from typing import List, Optional
from core.config import get_settings


class EmbeddingClient:
    """Client for generating dense vector embeddings via local Ollama."""

    def __init__(self, model_name: Optional[str] = None, base_url: Optional[str] = None):
        settings = get_settings()
        self.model = model_name or settings.ollama_embed_model
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.url = f"{self.base_url}/api/embeddings"
        self.timeout = settings.ollama_timeout_seconds

    def embed_text(self, text: str) -> List[float]:
        """Generates embedding vector for a single text string."""
        payload = {
            "model": self.model,
            "prompt": text,
        }
        try:
            resp = egress.request("ollama", "document embedding", "a document chunk", url=self.url,
                                  json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
            return data.get("embedding", [])
        except Exception as e:
            raise RuntimeError(f"Embedding generation failed for model '{self.model}': {e}")

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generates embedding vectors for a batch of text chunks."""
        embeddings = []
        for text in texts:
            embeddings.append(self.embed_text(text))
        return embeddings
