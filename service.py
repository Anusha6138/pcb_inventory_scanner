from pathlib import Path
import shutil

from config import (
    BOMS_DIR,
    DEFAULT_DB_PATH,
    IMAGES_ORIGINAL_DIR,
    IMAGES_PROCESSED_DIR,
    OUTPUT_GEMINI_DIR,
    OUTPUT_LOCAL_DIR,
)
from image_cleanup import (
    TWO_WEEKS_SECONDS,
    cleanup_images_older_than,
    delete_all_captured_images,
    delete_selected_images,
    list_captured_images,
)


def compute_tick_state(received_qty: int | float, required_qty: int | float | None) -> tuple[str, str | None]:
    """
    Returns (status, tick_color):
      - complete -> "green" when received_qty >= required_qty (> 0)
      - partial  -> "orange" when 0 < received_qty < required_qty
      - present  -> "green" when required_qty is None and received_qty > 0
      - unreceived -> None when received_qty <= 0
    """
    if received_qty <= 0:
        return "unreceived", None

    if required_qty is not None and required_qty > 0:
        if received_qty >= required_qty:
            return "complete", "green"
        return "partial", "orange"

    return "present", "green"


class InventoryService:
    def __init__(self, matcher=None, store=None):
        self.matcher = matcher
        self.store = store
        self.db_path = Path(DEFAULT_DB_PATH)
        self.boms_dir = Path(BOMS_DIR)
        self.images_original_dir = Path(IMAGES_ORIGINAL_DIR)
        self.images_processed_dir = Path(IMAGES_PROCESSED_DIR)
        self.output_gemini_dir = Path(OUTPUT_GEMINI_DIR)
        self.output_local_dir = Path(OUTPUT_LOCAL_DIR)

    def import_bom_workbook(self, source_xlsx_path: str | Path) -> Path:
        """Copies a chosen BOM spreadsheet into external BOMS_DIR (outside the repo)."""
        src = Path(source_xlsx_path)
        if not src.is_file():
            raise FileNotFoundError(f"BOM file not found: {src}")

        self.boms_dir.mkdir(parents=True, exist_ok=True)
        dest = self.boms_dir / src.name
        shutil.copy2(src, dest)
        return dest

    def export_bom_workbook(self, managed_xlsx_path: str | Path, destination_xlsx_path: str | Path) -> Path:
        """Exports the updated BOM workbook from external storage to a user-chosen path."""
        src = Path(managed_xlsx_path)
        dest = Path(destination_xlsx_path)
        if not src.is_file():
            raise FileNotFoundError(f"Managed BOM file not found: {src}")

        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return dest

    def update_quantity(
        self,
        row_index: int,
        new_qty: int | float,
        source: str = "manual_override",
        note: str = "",
    ) -> dict:
        """
        Applies a manual or scan-derived quantity, recalculates partial (orange)
        vs complete (green) tick status, persists to SQLite, and updates Excel safely.
        """
        clamped_qty = max(0, new_qty)

        # Update SQLite store if wired
        required_qty = None
        if self.store is not None and hasattr(self.store, "set_or_adjust_quantity"):
            clamped_qty, required_qty = self.store.set_or_adjust_quantity(
                row_index=row_index,
                new_qty=clamped_qty,
                source=source,
                note=note,
            )

        status, tick_color = compute_tick_state(clamped_qty, required_qty)

        # Update Excel workbook row & tick styling safely if matcher supports it
        excel_saved = False
        excel_pending = False
        if self.matcher is not None and hasattr(self.matcher, "update_row_qty_and_tick"):
            try:
                excel_saved = bool(
                    self.matcher.update_row_qty_and_tick(
                        row_index=row_index,
                        qty=clamped_qty,
                        tick_color=tick_color,
                    )
                )
            except PermissionError:
                excel_pending = True

        return {
            "row_index": row_index,
            "received_qty": clamped_qty,
            "required_qty": required_qty,
            "status": status,
            "tick_color": tick_color,
            "source": source,
            "excel_saved": excel_saved,
            "excel_pending": excel_pending,
        }

    # Image cleanup delegation (all paths stay outside the code repo)
    def get_captured_images(self, scope: str = "all") -> list[dict]:
        return list_captured_images(scope=scope)

    def delete_images(self, file_paths: list[str | Path]) -> dict:
        return delete_selected_images(file_paths)

    def clear_all_images(self, scope: str = "all") -> dict:
        return delete_all_captured_images(scope=scope)

    def run_auto_image_cleanup(self, max_age_seconds: int = TWO_WEEKS_SECONDS, scope: str = "all") -> dict:
        return cleanup_images_older_than(max_age_seconds=max_age_seconds, scope=scope)