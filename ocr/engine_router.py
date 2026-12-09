from pathlib import Path
from typing import Literal, Optional

from ocr.extraction import arrange_extracted_text
from ocr.gemini_extractor import extract_with_gemini
from ocr.orientation import detect_best_orientation
from ocr.preprocessing import load_image

ExtractionEngine = Literal["local", "gemini"]


def run_local_ocr(image_path: str | Path) -> dict:
    """
    Calls your existing local preprocessing, orientation, and reading-order
    extraction pipeline without modifying its logic.
    """
    path = Path(image_path)
    image = load_image(path)
    best, _ = detect_best_orientation(image)
    if best is None:
        raise RuntimeError("Local OCR could not process the image.")

    arranged = arrange_extracted_text(best["lines"], best["processed"])
    return {
        "engine": "local",
        "model": None,
        "angle": best["angle"],
        "part_number": None,
        "supplier_part_number": None,
        "description": None,
        "quantity": None,
        "unit": None,
        "manufacturer": None,
        "supplier": None,
        "po_number": None,
        "invoice_number": None,
        "lot_or_batch_number": None,
        "date_code": None,
        "coo_or_rohs": None,
        "needs_review": len(arranged["ordered_texts"]) == 0,
        "review_reason": None if arranged["ordered_texts"] else "No text detected by local OCR.",
        "all_text": arranged["ordered_texts"],
        "readable_lines": arranged["readable_lines"],
        "fields": arranged["fields"],
        "text_between_barcodes": arranged["text_between_barcodes"],
        "processed_image": best["processed"],
    }


def extract_label_by_engine(
    image_path: str | Path,
    engine: ExtractionEngine = "local",
    gemini_model: str = "gemini-2.5-flash",
) -> dict:
    """
    Explicitly runs either the separate local OCR pipeline or the separate
    Gemini API pipeline—no silent cross-switching unless you add a fallback flag.
    """
    if engine == "local":
        return run_local_ocr(image_path)
    if engine == "gemini":
        return extract_with_gemini(image_path, model=gemini_model)
    raise ValueError(f"Unsupported extraction engine: {engine}")