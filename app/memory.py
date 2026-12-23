"""Long-term memory in ChromaDB: what the team learned on earlier projects."""
import logging
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import settings

log = logging.getLogger(__name__)


@lru_cache
def _collection():
    client = chromadb.PersistentClient(str(settings.data_dir / "chroma"),
                                       ChromaSettings(anonymized_telemetry=False))
    return client.get_or_create_collection("demo_projects" if settings.demo_mode else "projects")


# Memory is helpful but optional, so a failure here is logged and never stops a project.
def remember(project_id: str, text: str) -> None:
    try:
        _collection().upsert(ids=[project_id], documents=[text])
    except Exception:
        log.exception("Could not save project memory")


def recall(query: str, count: int = 2) -> list[str]:
    try:
        collection = _collection()
        if not collection.count():
            return []
        return collection.query(query_texts=[query], n_results=count)["documents"][0]
    except Exception:
        log.exception("Could not read project memory")
        return []
