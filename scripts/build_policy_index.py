"""Embed the policy documents into ChromaDB (first run downloads a ~90 MB embedding model).

    python scripts/build_policy_index.py
"""
import _path  # noqa: F401
from app.rag.retriever import build_index
from app.services.database import init_db, session_scope
from app.services.policy_service import sync_policies

if __name__ == "__main__":
    init_db()
    with session_scope() as s:
        versions = sync_policies(s)
    print(f"Indexed {build_index()} chunks from {versions} policy versions.")
