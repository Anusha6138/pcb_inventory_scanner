from pathlib import Path
import time
from config import IMAGES_ORIGINAL_DIR, IMAGES_PROCESSED_DIR

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
TWO_WEEKS_SECONDS = 14 * 24 * 60 * 60


def _resolve_target_dirs(scope: str = "all") -> list[Path]:
    if scope == "original":
        return [IMAGES_ORIGINAL_DIR]
    if scope == "processed":
        return [IMAGES_PROCESSED_DIR]
    return [IMAGES_ORIGINAL_DIR, IMAGES_PROCESSED_DIR]


def list_captured_images(scope: str = "all") -> list[dict]:
    """Returns metadata for captured images stored outside the code repo."""
    now = time.time()
    records: list[dict] = []

    for folder in _resolve_target_dirs(scope):
        if not folder.exists():
            continue
        for entry in sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not entry.is_file() or entry.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            try:
                stat = entry.stat()
                age_days = round((now - stat.st_mtime) / 86400, 1)
                records.append({
                    "name": entry.name,
                    "path": str(entry),
                    "folder": folder.name,
                    "size_bytes": stat.st_size,
                    "age_days": age_days,
                })
            except OSError:
                continue

    return records


def delete_selected_images(file_paths: list[str | Path]) -> dict:
    deleted = 0
    freed_bytes = 0
    errors: list[str] = []

    for raw in file_paths:
        path = Path(raw)
        try:
            if path.is_file():
                size = path.stat().st_size
                path.unlink()
                deleted += 1
                freed_bytes += size
        except OSError as exc:
            errors.append(f"{path.name}: {exc}")

    return {
        "deleted": deleted,
        "freed_bytes": freed_bytes,
        "errors": errors,
    }


def delete_all_captured_images(scope: str = "all") -> dict:
    targets: list[Path] = []
    for folder in _resolve_target_dirs(scope):
        if folder.exists():
            targets.extend(
                p for p in folder.iterdir()
                if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
            )
    return delete_selected_images(targets)


def cleanup_images_older_than(
    max_age_seconds: int = TWO_WEEKS_SECONDS,
    scope: str = "all",
) -> dict:
    cutoff = time.time() - max_age_seconds
    expired: list[Path] = []

    for folder in _resolve_target_dirs(scope):
        if not folder.exists():
            continue
        for entry in folder.iterdir():
            if not entry.is_file() or entry.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            try:
                if entry.stat().st_mtime < cutoff:
                    expired.append(entry)
            except OSError:
                continue

    result = delete_selected_images(expired)
    result["cutoff_days"] = max_age_seconds // 86400
    return result