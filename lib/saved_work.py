"""Read-only metadata for existing exports; this module never opens their contents."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class SavedExport:
    relative_path: str
    kind: str
    size_bytes: int
    modified_at: datetime


def list_saved_exports(data_dir: Path) -> list[SavedExport]:
    """Inventory known output folders without following links or changing files."""
    exports: list[SavedExport] = []

    def add(path: Path, kind: str) -> None:
        try:
            if path.is_symlink() or not path.is_file() or path.name.startswith("."):
                return
            info = path.stat()
            exports.append(SavedExport(
                relative_path=path.relative_to(data_dir).as_posix(),
                kind=kind,
                size_bytes=info.st_size,
                modified_at=datetime.fromtimestamp(info.st_mtime, timezone.utc),
            ))
        except (OSError, ValueError, OverflowError):
            # A missing/unreadable export must not prevent access to saved rooms.
            return

    for folder, kinds in (
        ("transcripts", {".txt": "Transcript", ".html": "HTML brief", ".md": "Run report"}),
        ("final", {".md": "Final draft"}),
    ):
        directory = data_dir / folder
        try:
            if directory.is_symlink() or not directory.is_dir():
                continue
            for path in directory.iterdir():
                kind = kinds.get(path.suffix.lower())
                if kind:
                    add(path, kind)
        except OSError:
            continue

    directory = data_dir / "pipelines"
    try:
        if not directory.is_symlink() and directory.is_dir():
            for child in directory.iterdir():
                if not child.is_symlink() and child.is_dir() and not child.name.startswith("."):
                    add(child / "index.md", "Pipeline index")
    except OSError:
        pass

    return sorted(exports, key=lambda item: (-item.modified_at.timestamp(), item.relative_path))
