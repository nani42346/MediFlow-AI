"""Local sentence-transformer embeddings (no API key needed)."""
import threading
from functools import lru_cache

from app.config import get_settings

_lock = threading.Lock()


@lru_cache
def _load():
    from langchain_huggingface import HuggingFaceEmbeddings

    options = {"model_name": get_settings().embedding_model, "encode_kwargs": {"normalize_embeddings": True}}
    try:  # use the downloaded copy first, so the app also works offline
        return HuggingFaceEmbeddings(model_kwargs={"device": "cpu", "local_files_only": True}, **options)
    except Exception:
        return HuggingFaceEmbeddings(model_kwargs={"device": "cpu"}, **options)


def get_embeddings():
    with _lock:
        return _load()
