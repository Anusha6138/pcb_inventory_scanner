import argparse
from collections import deque
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import IMAGES_ORIGINAL_DIR, OUTPUT_DIR
from image_cleanup import cleanup_images_older_than
from ocr.gemini_extractor import extract_with_gemini

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _make_serializable(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _make_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_make_serializable(item) for item in obj]
    if hasattr(obj, "model_dump"):
        return _make_serializable(obj.model_dump())
    if hasattr(obj, "tolist"):
        return _make_serializable(obj.tolist())
    return str(obj)


def _save_json(target_dir: Path, filename: str, payload: dict[str, Any]) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    out_file = target_dir / filename
    out_file.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return out_file


def _build_image_queue(source_path: Path) -> deque[Path]:
    if source_path.is_file():
        return deque([source_path])

    if source_path.is_dir():
        files = sorted(
            (
                p
                for p in source_path.iterdir()
                if p.is_file() and p.suffix.lower() in _IMAGE_EXTENSIONS
            ),
            key=lambda p: p.name.lower(),
        )
        return deque(files)

    raise FileNotFoundError(f"Path not found: {source_path}")


def _create_bom_matcher(args: argparse.Namespace):
    if not args.bom:
        return None

    from inventory.bom_matcher import BomMatcher

    return BomMatcher(
        excel_path=args.bom,
        sheet_name=args.sheet,
        part_column=args.part_col,
        model=args.bom_model or args.model,
    )


def _print_bom_summary(bom_status: dict[str, Any] | None) -> None:
    if bom_status is None:
        return

    qty_info = ""
    if bom_status.get("received_qty") is not None:
        rec = bom_status["received_qty"]
        req = bom_status.get("required_qty")
        short = bom_status.get("shortage_qty")
        if req is not None:
            qty_info = f" | Qty: {rec}/{req} (Shortage: {short})"
        else:
            qty_info = f" | Qty: {rec}"

    extra = " | Added to 'Not in BOM' tab" if bom_status.get("not_in_bom_logged") else ""

    print(
        f"BOM Match: {bom_status['status']} | "
        f"Row: {bom_status.get('matched_row')} | "
        f"Part: {bom_status.get('matched_part_number')}{qty_info} | "
        f"Tick: {bom_status.get('tick_state')} (Written: {bom_status.get('tick_written')}){extra}"
    )


def _archive_original_image(image_path: Path) -> Path:
    """Copy scanned image into external IMAGES_ORIGINAL_DIR outside the code repo."""
    IMAGES_ORIGINAL_DIR.mkdir(parents=True, exist_ok=True)
    if image_path.resolve().parent == IMAGES_ORIGINAL_DIR.resolve():
        return image_path

    dest = IMAGES_ORIGINAL_DIR / image_path.name
    if dest.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        dest = IMAGES_ORIGINAL_DIR / f"{image_path.stem}_{stamp}{image_path.suffix}"

    shutil.copy2(image_path, dest)
    return dest


def _process_single_image(
    image_path: Path,
    args: argparse.Namespace,
    output_root: Path,
    matcher: Any,
    local_pipeline_fn: Any = None,
) -> dict[str, Any]:
    managed_image_path = _archive_original_image(image_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")

    if args.engine == "gemini":
        raw_result = extract_with_gemini(managed_image_path, model=args.model)
        engine_name = raw_result.get("engine", "gemini")
        model_name = raw_result.get("model", args.model)
        sub_dir = "gemini"
        file_suffix = f"gemini_{stamp}.json"
    else:
        if local_pipeline_fn is None:
            raise ValueError("local_pipeline_fn is required when args.engine is 'local'")
        raw_result = local_pipeline_fn(managed_image_path)
        engine_name = "local"
        model_name = None
        sub_dir = "local"
        file_suffix = f"local_{stamp}.json"

    serialized_result = _make_serializable(raw_result)
    saved_path = _save_json(
        target_dir=output_root / sub_dir,
        filename=f"{managed_image_path.stem}_{file_suffix}",
        payload={
            "engine": engine_name,
            "model": model_name,
            "source_image": str(managed_image_path),
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            "result": serialized_result,
        },
    )

    bom_status = (
        matcher.match_and_mark(
            scan_result=raw_result,
            interactive=not args.no_confirm,
            image_path=managed_image_path,
        )
        if matcher is not None
        else None
    )

    if not args.json:
        if engine_name == "gemini":
            print(f"Engine: {engine_name} ({model_name})")
            print(f"Saved To: {saved_path}")
            print(
                f"Needs Review: {raw_result.get('needs_review')} "
                f"({raw_result.get('review_reason') or 'none'})"
            )
            print("Entries:")
            for item in raw_result.get("entries") or []:
                print(f"  {item.get('key')}: {item.get('value')}")
            print("Raw Lines:")
            for line in raw_result.get("raw_lines") or []:
                print(f"  - {line}")
        else:
            print("Engine: local")
            print(f"Saved To: {saved_path}")
        _print_bom_summary(bom_status)

    if engine_name == "gemini" and isinstance(raw_result, dict):
        out = {
            **raw_result,
            "source_image": str(managed_image_path),
            "saved_to": str(saved_path),
        }
    else:
        out = {
            "engine": engine_name,
            "source_image": str(managed_image_path),
            "result": serialized_result,
            "saved_to": str(saved_path),
        }

    if bom_status is not None:
        out["bom_match"] = bom_status
    return out


def main() -> None:
    cleanup_images_older_than()

    parser = argparse.ArgumentParser(description="PCB component label OCR")
    parser.add_argument("image", help="Path to a label image or a folder of label images")
    parser.add_argument(
        "--engine",
        choices=["local", "gemini"],
        default="local",
        help="Extraction engine: 'local' or 'gemini'",
    )
    parser.add_argument(
        "--model",
        default="gemini-3.5-flash-lite",
        help="Gemini model name when --engine gemini is selected",
    )
    parser.add_argument(
        "--bom-model",
        default=None,
        help="Optional separate Gemini model name for BOM matching (defaults to --model)",
    )
    parser.add_argument(
        "--output-dir",
        default=str(OUTPUT_DIR),
        help="Base output directory containing 'local/' and 'gemini/' folders",
    )
    parser.add_argument(
        "--bom",
        default=None,
        help="Path to BOM Excel file (.xlsx) to search, accumulate qty, and mark '✓' on match",
    )
    parser.add_argument(
        "--sheet",
        default=None,
        help="Optional Excel sheet name (defaults to active sheet)",
    )
    parser.add_argument(
        "--part-col",
        default=None,
        help="Optional BOM part number column header name",
    )
    parser.add_argument(
        "--no-confirm",
        action="store_true",
        help="Do not prompt interactively when matches are ambiguous",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print structured output as JSON",
    )

    args = parser.parse_args()
    source_path = Path(args.image)
    output_root = Path(args.output_dir)

    try:
        queue = _build_image_queue(source_path)
    except FileNotFoundError as error:
        print(f"Error: {error}")
        sys.exit(1)

    if not queue:
        print(f"No supported image files found in: {source_path}")
        sys.exit(0)

    try:
        matcher = _create_bom_matcher(args)
        local_pipeline_fn = None
        if args.engine == "local":
            from processing.image_pipeline import process_image

            local_pipeline_fn = process_image
    except Exception as error:
        print(f"\nInitialization failed: {error}")
        sys.exit(1)

    total_count = len(queue)
    processed_count = 0
    bom_updated_count = 0
    not_in_bom_count = 0
    error_count = 0
    json_outputs: list[dict[str, Any]] = []

    while queue:
        current_image = queue.popleft()
        remaining = len(queue)
        position = total_count - remaining

        if not args.json:
            print(f"\n=== Queue [{position}/{total_count}] ({remaining} left): {current_image.name} ===")

        try:
            item_out = _process_single_image(
                image_path=current_image,
                args=args,
                output_root=output_root,
                matcher=matcher,
                local_pipeline_fn=local_pipeline_fn,
            )
            processed_count += 1
            bom_info = item_out.get("bom_match")
            if isinstance(bom_info, dict):
                if bom_info.get("tick_written"):
                    bom_updated_count += 1
                if bom_info.get("not_in_bom_logged"):
                    not_in_bom_count += 1
            if args.json:
                json_outputs.append(item_out)
        except Exception as error:
            error_count += 1
            err_msg = f"Failed to process {current_image.name}: {error}"
            if args.json:
                json_outputs.append({"source_image": str(current_image), "error": str(error)})
            else:
                print(f"\n[Queue Error] {err_msg}")

    if args.json:
        print(
            json.dumps(
                {
                    "total": total_count,
                    "processed": processed_count,
                    "bom_updated": bom_updated_count,
                    "not_in_bom": not_in_bom_count,
                    "errors": error_count,
                    "items": json_outputs,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(
            f"\nQueue finished: {processed_count}/{total_count} processed, "
            f"{bom_updated_count} BOM rows updated, "
            f"{not_in_bom_count} added to 'Not in BOM', "
            f"{error_count} errors."
        )

    if error_count > 0 and processed_count == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()