from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from config import BOMS_DIR, OUTPUT_DIR
from image_cleanup import cleanup_images_older_than
from inventory.bom_matcher import BomMatcher
from main import _build_image_queue, _process_single_image


def import_bom_to_appdata(source_xlsx: str | Path, overwrite: bool = False) -> Path:
    src = Path(source_xlsx)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"BOM file not found: {src}")

    BOMS_DIR.mkdir(parents=True, exist_ok=True)
    dest = BOMS_DIR / src.name

    if dest.exists() and not overwrite:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        dest = BOMS_DIR / f"{src.stem}_{stamp}{src.suffix}"

    shutil.copy2(src, dest)
    return dest


class ScanQueueWorker(QThread):
    progress = Signal(int, int, str)
    status_msg = Signal(str)
    item_done = Signal(dict)
    finished_run = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        image_source: str | Path,
        engine: str = "gemini",
        model: str = "gemini-3.5-flash-lite",
        bom_path: str | Path | None = None,
        sheet_name: str | None = None,
        part_col: str | None = None,
        no_confirm: bool = True,
        output_dir: Path = OUTPUT_DIR,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.image_source = Path(image_source)
        self.engine = engine
        self.model = model
        self.bom_path = Path(bom_path) if bom_path else None
        self.sheet_name = sheet_name or None
        self.part_col = part_col or None
        self.no_confirm = no_confirm
        self.output_dir = Path(output_dir)

    def run(self) -> None:
        try:
            cleanup_images_older_than()
            queue = _build_image_queue(self.image_source)
            if not queue:
                self.finished_run.emit(
                    {
                        "total": 0,
                        "processed": 0,
                        "bom_updated": 0,
                        "not_in_bom": 0,
                        "errors": 0,
                    }
                )
                return

            matcher = None
            if self.bom_path:
                matcher = BomMatcher(
                    excel_path=self.bom_path,
                    sheet_name=self.sheet_name,
                    part_column=self.part_col,
                    model=self.model,
                )

            local_pipeline_fn = None
            if self.engine == "local":
                from processing.image_pipeline import process_image

                local_pipeline_fn = process_image

            class _Args:
                pass

            args = _Args()
            args.engine = self.engine
            args.model = self.model
            args.no_confirm = self.no_confirm
            args.json = False
            args.bom = str(self.bom_path) if self.bom_path else None
            args.sheet = self.sheet_name
            args.part_col = self.part_col

            total = len(queue)
            processed = 0
            bom_updated = 0
            not_in_bom = 0
            errors = 0

            while queue:
                current = queue.popleft()
                idx = total - len(queue)
                self.progress.emit(idx, total, current.name)
                self.status_msg.emit(f"Scanning [{idx}/{total}]: {current.name} ({self.engine})...")

                try:
                    out = _process_single_image(
                        image_path=current,
                        args=args,
                        output_root=self.output_dir,
                        matcher=matcher,
                        local_pipeline_fn=local_pipeline_fn,
                    )
                    processed += 1
                    bom_info = out.get("bom_match")
                    if isinstance(bom_info, dict):
                        if bom_info.get("tick_written"):
                            bom_updated += 1
                        if bom_info.get("not_in_bom_logged"):
                            not_in_bom += 1
                        self.status_msg.emit(
                            f"Scanned {current.name} — status: {bom_info.get('status')}, "
                            f"part: {bom_info.get('matched_part_number') or '—'}, "
                            f"tick: {bom_info.get('tick_state') or 'none'}"
                        )
                    else:
                        self.status_msg.emit(f"Scanned {current.name} — saved output.")
                    self.item_done.emit(out)
                except Exception as exc:
                    errors += 1
                    self.status_msg.emit(f"Error on {current.name}: {exc}")

            self.finished_run.emit(
                {
                    "total": total,
                    "processed": processed,
                    "bom_updated": bom_updated,
                    "not_in_bom": not_in_bom,
                    "errors": errors,
                }
            )
        except Exception as exc:
            self.failed.emit(str(exc))