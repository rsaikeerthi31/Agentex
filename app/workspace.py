"""Each project's generated files, kept in their own folder on disk."""
import re
import shutil
from pathlib import Path, PurePosixPath

from app.config import settings


def folder(project_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", project_id):
        raise ValueError("Invalid project id")
    return settings.data_dir / "workspaces" / project_id


def clean_path(path: str) -> str:
    """Normalise a path written by an agent and refuse anything outside the project."""
    parts = PurePosixPath(path.replace("\\", "/")).parts
    if not parts or any(p in ("..", "/") or ":" in p or "\0" in p for p in parts):
        raise ValueError(f"Unsafe file path: {path!r}")
    return "/".join(parts)


def save(project_id: str, files: dict[str, str]) -> int:
    """Make the folder match `files` exactly."""
    root = folder(project_id)
    cleaned = {clean_path(path): content for path, content in files.items()}
    if root.exists():
        shutil.rmtree(root)
    for path, content in cleaned.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    return len(cleaned)
