from pathlib import Path
import cv2

from config import OUTPUT_DIR, PROCESSED_DIR

from ocr.preprocessing import load_image
from ocr.orientation import detect_best_orientation
from ocr.extraction import (
    arrange_extracted_text,
    extract_spatial_part_number,
)

from processing.result_formatter import save_json, save_text
from utils.file_utils import get_output_paths


def process_image(image_path):
    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    # Step 1: Load image
    image = load_image(image_path)

    # Step 2: Detect the best orientation
    best, comparisons = detect_best_orientation(image)

    if best is None:
        raise RuntimeError(
            "OCR could not process the image."
        )

    lines = best["lines"]
    processed_image = best["processed"]

    # Step 3: Extract all text first and arrange into reading order,
    # readable lines, and colon-based key-value pairs.
    arranged = arrange_extracted_text(lines, processed_image)
    ordered_texts = arranged["ordered_texts"]
    readable_lines = arranged["readable_lines"]
    fields = arranged["fields"]

    # Step 4: Optional barcode-gap check without hardcoding part rules.
    spatial_part_number = extract_spatial_part_number(
        lines,
        processed_image,
    )

    if (
        spatial_part_number
        and not fields
        and "PART NO" not in fields
    ):
        fields["PART NO"] = spatial_part_number

    # Step 5: Generate output paths
    paths = get_output_paths(
        image_path,
        OUTPUT_DIR,
        PROCESSED_DIR,
    )

    # Step 6: Save processed image
    if not cv2.imwrite(
        str(paths["processed_image"]),
        processed_image,
    ):
        raise RuntimeError(
            "Could not save processed image."
        )

    # # Step 7: Save JSON and TXT with all extracted text + arranged views
    # save_json(
    #     fields,
    #     paths["json"],
    #     ordered_texts=ordered_texts,
    #     readable_lines=readable_lines,
    #     text_between_barcodes=spatial_part_number,
    # )
    # save_text(
    #     fields,
    #     paths["text"],
    #     ordered_texts=ordered_texts,
    #     readable_lines=readable_lines,
    # )

    # Step 8: Display results
    print("\nOCR PROCESSING COMPLETE")
    print("-----------------------")
    print("Image:", image_path.name)
    print("Selected orientation:", best["angle"])
    print("Detected text blocks:", len(lines))
    print("Arranged readable lines:", len(readable_lines))
    print("Extracted key-value pairs:", len(fields))

    print("\nALL EXTRACTED TEXT (READING ORDER)")
    for text in ordered_texts:
        print(f"- {text}")

    print("\nREADABLE LINES")
    for line in readable_lines:
        print(f"- {line}")

    print("\nEXTRACTED FIELDS")
    for key, value in fields.items():
        print(f"{key}: {value}")

    print("\nORIENTATION COMPARISON")
    for comparison in comparisons:
        print(comparison)

    print("\nSaved processed image:", paths["processed_image"])
    print("Saved JSON:", paths["json"])
    print("Saved TXT:", paths["text"])

    return {
        "all_text": ordered_texts,
        "readable_lines": readable_lines,
        "fields": fields,
        "text_between_barcodes": spatial_part_number,
    }