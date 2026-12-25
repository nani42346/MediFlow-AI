"""ChromaDB policy search. Similarity finds candidates; policy_service decides authority."""
import hashlib
import logging
import re
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Policy
from app.rag.document_loader import load_policy_chunks
from app.rag.embeddings import get_embeddings
from app.services.database import get_clock
from app.services.policy_service import effective_status, policy_files, resolve_authority

log = logging.getLogger(__name__)
COLLECTION = "hospital_policies"
MIN_SIMILARITY = 0.28       # below this a chunk is treated as not relevant
_lock = threading.RLock()     # opening the store twice at once makes ChromaDB fail
_store = None


def _fingerprint() -> str:
    digest = hashlib.sha256(get_settings().embedding_model.encode())
    for path in policy_files():
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def _client():
    import chromadb
    from chromadb.config import Settings as ChromaSettings

    return chromadb.PersistentClient(path=str(get_settings().chroma_dir), settings=ChromaSettings(anonymized_telemetry=False))


def _open(client, fingerprint: str):
    from langchain_chroma import Chroma

    return Chroma(client=client, collection_name=COLLECTION, embedding_function=get_embeddings(),
                  collection_metadata={"hnsw:space": "cosine", "fingerprint": fingerprint})


def build_index() -> int:
    """Rebuild the vector store from the policy files."""
    global _store
    with _lock:
        client, chunks = _client(), load_policy_chunks()
        if COLLECTION in [c.name for c in client.list_collections()]:
            client.delete_collection(COLLECTION)
        _store = _open(client, _fingerprint())
        _store.add_documents(chunks)
        return len(chunks)


def get_store():
    """Open the index, rebuilding it when it is missing or the policy files have changed."""
    global _store
    with _lock:
        if _store is None:
            client = _client()
            found = [c for c in client.list_collections() if c.name == COLLECTION]
            if not found or (client.get_collection(COLLECTION).metadata or {}).get("fingerprint") != _fingerprint():
                log.info("Policy index is missing or out of date: rebuilding")
                build_index()
            else:
                _store = _open(client, _fingerprint())
        return _store


def _keyword_search(session: Session, query: str, k: int) -> list[dict]:
    """Backup search used only when the vector store cannot be opened."""
    words = set(re.findall(r"[a-z]{4,}", query.lower()))
    hits = []
    for p in session.scalars(select(Policy)):
        for part in re.split(r"\n## ", p.content)[1:]:
            section, _, text = part.partition("\n")
            overlap = len(words & set(re.findall(r"[a-z]{4,}", (p.policy_name + " " + part).lower())))
            if overlap:
                hits.append({"policy_version_id": p.policy_version_id, "policy_id": p.policy_id, "section": section,
                             "excerpt": text.strip()[:700], "similarity": round(overlap / len(words), 3)})
    return sorted(hits, key=lambda h: -h["similarity"])[:k]


def _vector_search(query: str, k: int, where: dict | None = None) -> list[dict]:
    hits = []
    for doc, distance in get_store().similarity_search_with_score(query, k=k, filter=where):
        if 1 - distance >= MIN_SIMILARITY:
            hits.append({"policy_version_id": doc.metadata["policy_version_id"], "policy_id": doc.metadata["policy_id"], "section": doc.metadata["section"],
                         "excerpt": doc.page_content.split("\n", 1)[-1], "similarity": round(1 - distance, 3)})
    return hits


def search_policies(session: Session, query: str, k: int = 6, policy_ids: list[str] | None = None) -> dict:
    """Search, then split the results into usable evidence and rejected versions."""
    mode, warnings = "semantic", []
    where = {"policy_id": {"$in": policy_ids}} if policy_ids else None
    today = get_clock(session).date()
    in_force = [p.policy_version_id for p in session.scalars(select(Policy))
                if effective_status(p, today) == "Approved" and (not policy_ids or p.policy_id in policy_ids)]
    try:
        # Versions in force are searched separately, so old or draft text can never push them out of the results.
        hits = _vector_search(query, k, {"policy_version_id": {"$in": in_force}}) if in_force else []
        others = _vector_search(query, k, where)
    except Exception as exc:
        log.warning("Vector search unavailable, using keyword search: %s", exc)
        mode = "keyword"
        warnings.append("Semantic policy search is unavailable, so keyword search was used.")
        hits = others = [h for h in _keyword_search(session, query, k * 2) if not policy_ids or h["policy_id"] in policy_ids]
    authority = {pid: resolve_authority(session, pid) for pid in dict.fromkeys(h["policy_id"] for h in hits + others)}
    usable, rejected, seen = [], [], set()
    for h in hits + others:
        key = (h["policy_version_id"], h["section"], h["excerpt"][:60])
        if key in seen:
            continue
        seen.add(key)
        auth = authority[h["policy_id"]]
        active = {v["policy_version_id"]: v for v in auth["active_versions"]}
        excluded = {v["policy_version_id"]: v for v in auth["excluded_versions"]}
        if h["policy_version_id"] in active:
            usable.append({**h, **active[h["policy_version_id"]], "in_conflict": auth["state"] == "conflict"})
        else:
            rejected.append({**h, **excluded[h["policy_version_id"]]})
    usable.sort(key=lambda h: -h["similarity"])
    return {"query": query, "mode": mode, "results": usable[:k], "rejected": rejected[:k], "authority": list(authority.values()), "warnings": warnings}
