import json
from functools import lru_cache

from langchain_ollama import OllamaEmbeddings

from app.config import get_settings

# Qwen3 embedding models expect an instruction on queries only, not on stored passages.
QUERY_INSTRUCTION = "Given a topic or question, retrieve software architecture textbook passages that cover it"


@lru_cache
def get_embeddings() -> OllamaEmbeddings:
    settings = get_settings()
    return OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url)


def embed_query(query: str) -> list[float]:
    return get_embeddings().embed_query(f"Instruct: {QUERY_INSTRUCTION}\nQuery:{query}")


def embed_passages(passages: list[str]) -> list[list[float]]:
    return get_embeddings().embed_documents(passages)


def to_sql_vector(vector: list[float]) -> str:
    return json.dumps(vector)
