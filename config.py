import os
from pathlib import Path

# Code repository root (keep for source/asset lookups only)
REPO_DIR = Path(__file__).resolve().parent
BASE_DIR = REPO_DIR


def _resolve_app_data_dir() -> Path:
    override = os.environ.get("PCB_SCANNER_DATA_DIR", "").strip()
    if override:
        return Path(override)

    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / "PCBInventoryScanner"

    return Path.home() / ".pcb_inventory_scanner"


APP_DATA_DIR = _resolve_app_data_dir()
DEFAULT_DB_PATH = APP_DATA_DIR / "inventory.db"

IMAGES_DIR = APP_DATA_DIR / "images"
IMAGES_ORIGINAL_DIR = IMAGES_DIR / "original"
IMAGES_PROCESSED_DIR = IMAGES_DIR / "processed"

OUTPUT_DIR = APP_DATA_DIR / "output"
OUTPUT_GEMINI_DIR = OUTPUT_DIR / "gemini"
OUTPUT_LOCAL_DIR = OUTPUT_DIR / "local"

BOMS_DIR = APP_DATA_DIR / "boms"

# Backward-compatible aliases for any modules importing the older names
ORIGINAL_DIR = IMAGES_ORIGINAL_DIR
PROCESSED_DIR = IMAGES_PROCESSED_DIR

# Vision / OCR settings
OCR_LANGUAGE = "en"
USE_GPU = False

IMAGE_SCALE_FACTOR = 2
ROTATION_ANGLES = [0, 90, 180, 270]

# Create external runtime directories outside the code repository
for folder in [
    APP_DATA_DIR,
    IMAGES_ORIGINAL_DIR,
    IMAGES_PROCESSED_DIR,
    OUTPUT_DIR,
    OUTPUT_GEMINI_DIR,
    OUTPUT_LOCAL_DIR,
    BOMS_DIR,
]:
    folder.mkdir(parents=True, exist_ok=True)