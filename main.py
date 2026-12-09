
# import cv2
# import json
# import sys
# import re
# import math
# from pathlib import Path

# import numpy as np
# from PIL import Image, ImageOps
# from paddleocr import PaddleOCR


# # --------------------------------------------------
# # 1. PROJECT DIRECTORIES
# # --------------------------------------------------

# BASE_DIR = Path(__file__).resolve().parent

# ORIGINAL_DIR = BASE_DIR / "images" / "original"
# PROCESSED_DIR = BASE_DIR / "images" / "processed"
# OUTPUT_DIR = BASE_DIR / "output"

# for folder in [ORIGINAL_DIR, PROCESSED_DIR, OUTPUT_DIR]:
#     folder.mkdir(parents=True, exist_ok=True)


# # --------------------------------------------------
# # 2. INITIALIZE OCR ENGINE
# # --------------------------------------------------

# print("Initializing PaddleOCR...")

# ocr = PaddleOCR(
#     use_angle_cls=True,
#     lang="en",
#     use_gpu=False,
#     show_log=False
# )

# print("PaddleOCR initialized successfully.")


# # --------------------------------------------------
# # 3. LOAD IMAGE
# #    PIL corrects EXIF orientation when available.
# # --------------------------------------------------

# def load_image(image_path):
#     image_path = Path(image_path)

#     if not image_path.exists():
#         raise FileNotFoundError(
#             f"Image not found: {image_path}"
#         )

#     with Image.open(image_path) as pil_image:
#         pil_image = ImageOps.exif_transpose(pil_image)
#         pil_image = pil_image.convert("RGB")

#         image = np.array(pil_image)

#     # Convert RGB to OpenCV BGR format
#     image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

#     return image


# # --------------------------------------------------
# # 4. IMAGE PREPROCESSING
# # --------------------------------------------------

# def preprocess_image(image):
#     """
#     Improve image readability before OCR.

#     Steps:
#     - Convert to grayscale
#     - Enlarge image
#     - Reduce noise
#     - Improve contrast
#     - Convert back to BGR for PaddleOCR
#     """

#     gray = cv2.cvtColor(
#         image,
#         cv2.COLOR_BGR2GRAY
#     )

#     # Enlarge image to help OCR read small characters
#     height, width = gray.shape

#     enlarged = cv2.resize(
#         gray,
#         (width * 2, height * 2),
#         interpolation=cv2.INTER_CUBIC
#     )

#     # Reduce image noise while preserving edges
#     denoised = cv2.bilateralFilter(
#         enlarged,
#         9,
#         75,
#         75
#     )

#     # Improve local contrast
#     clahe = cv2.createCLAHE(
#         clipLimit=2.0,
#         tileGridSize=(8, 8)
#     )

#     enhanced = clahe.apply(denoised)

#     # PaddleOCR receives a 3-channel image
#     enhanced_bgr = cv2.cvtColor(
#         enhanced,
#         cv2.COLOR_GRAY2BGR
#     )

#     return enhanced_bgr


# # --------------------------------------------------
# # 5. ROTATE IMAGE
# # --------------------------------------------------

# def rotate_image(image, angle):
#     """
#     Rotate image clockwise by the requested angle.
#     """

#     if angle == 0:
#         return image.copy()

#     elif angle == 90:
#         return cv2.rotate(
#             image,
#             cv2.ROTATE_90_CLOCKWISE
#         )

#     elif angle == 180:
#         return cv2.rotate(
#             image,
#             cv2.ROTATE_180
#         )

#     elif angle == 270:
#         return cv2.rotate(
#             image,
#             cv2.ROTATE_90_COUNTERCLOCKWISE
#         )

#     return image


# # --------------------------------------------------
# # 6. EXTRACT OCR RESULTS
# # --------------------------------------------------

# def extract_text(image):
#     """
#     Extract text, confidence and bounding boxes.

#     Supports the standard PaddleOCR 2.x result structure.
#     """

#     results = ocr.ocr(
#         image,
#         cls=True
#     )

#     extracted_lines = []

#     if not results:
#         return extracted_lines

#     page_results = results[0]

#     if not page_results:
#         return extracted_lines

#     for item in page_results:

#         if not item or len(item) < 2:
#             continue

#         bounding_box = item[0]
#         recognition = item[1]

#         if not recognition or len(recognition) < 2:
#             continue

#         text = str(recognition[0]).strip()
#         confidence = float(recognition[1])

#         if not text:
#             continue

#         extracted_lines.append({
#             "text": text,
#             "confidence": round(confidence, 4),
#             "bounding_box": [
#                 [float(point[0]), float(point[1])]
#                 for point in bounding_box
#             ]
#         })

#     return extracted_lines


# # --------------------------------------------------
# # 7. SCORE OCR RESULT
# # --------------------------------------------------

# def calculate_ocr_score(lines):
#     """
#     Estimate which orientation produced the most useful OCR.

#     This is a selection heuristic, not a guarantee
#     that the recognized text is correct.
#     """

#     if not lines:
#         return 0.0

#     total_weight = 0
#     weighted_confidence = 0
#     total_alphanumeric = 0

#     for line in lines:

#         text = line["text"]
#         confidence = line["confidence"]

#         alphanumeric_count = len(
#             re.findall(r"[A-Za-z0-9]", text)
#         )

#         weight = max(alphanumeric_count, 1)

#         total_weight += weight

#         weighted_confidence += (
#             confidence * weight
#         )

#         total_alphanumeric += alphanumeric_count

#     if total_weight == 0:
#         return 0.0

#     average_confidence = (
#         weighted_confidence / total_weight
#     )

#     # Prefer useful text volume, not confidence alone
#     text_bonus = min(total_alphanumeric, 300) / 100

#     line_bonus = min(len(lines), 20) * 0.01

#     score = (
#         average_confidence * (1 + text_bonus)
#         + line_bonus
#     )

#     return round(score, 4)


# # --------------------------------------------------
# # 8. TEST ALL FOUR ORIENTATIONS
# # --------------------------------------------------

# def find_best_orientation(original_image):

#     orientations = [0, 90, 180, 270]

#     candidates = []

#     print("\nTesting image orientations...\n")

#     for angle in orientations:

#         print(f"Processing orientation: {angle} degrees")

#         rotated = rotate_image(
#             original_image,
#             angle
#         )

#         processed = preprocess_image(
#             rotated
#         )

#         lines = extract_text(
#             processed
#         )

#         score = calculate_ocr_score(
#             lines
#         )

#         candidates.append({
#             "angle": angle,
#             "image": processed,
#             "lines": lines,
#             "score": score
#         })

#         print(
#             f"Orientation {angle} degrees: "
#             f"{len(lines)} text lines, "
#             f"score = {score}"
#         )

#     # Select candidate with the highest heuristic score
#     best_candidate = max(
#         candidates,
#         key=lambda candidate: candidate["score"]
#     )

#     return best_candidate, candidates


# # --------------------------------------------------
# # 9. SAVE OCR OUTPUT
# # --------------------------------------------------

# def save_results(image_path, best_candidate, candidates):

#     image_name = Path(image_path).stem

#     text_file = OUTPUT_DIR / f"{image_name}_ocr.txt"

#     json_file = OUTPUT_DIR / f"{image_name}_ocr.json"

#     processed_file = (
#         PROCESSED_DIR / f"{image_name}_corrected.jpg"
#     )

#     # Save best orientation image
#     cv2.imwrite(
#         str(processed_file),
#         best_candidate["image"]
#     )

#     # Save readable text file
#     with open(
#         text_file,
#         "w",
#         encoding="utf-8"
#     ) as file:

#         file.write(
#             f"Selected orientation: "
#             f"{best_candidate['angle']} degrees\n"
#         )

#         file.write(
#             f"OCR score: {best_candidate['score']}\n\n"
#         )

#         file.write("EXTRACTED TEXT\n")
#         file.write("=" * 50 + "\n\n")

#         for line in best_candidate["lines"]:

#             file.write(
#                 f"Text: {line['text']}\n"
#             )

#             file.write(
#                 f"Confidence: {line['confidence']}\n"
#             )

#             file.write(
#                 f"Bounding box: {line['bounding_box']}\n\n"
#             )

#     # Save structured JSON output
#     json_data = {
#         "source_image": Path(image_path).name,
#         "selected_orientation_degrees": best_candidate["angle"],
#         "ocr_score": best_candidate["score"],
#         "extracted_lines": best_candidate["lines"],
#         "orientation_comparison": [
#             {
#                 "angle": candidate["angle"],
#                 "score": candidate["score"],
#                 "line_count": len(candidate["lines"])
#             }
#             for candidate in candidates
#         ]
#     }

#     with open(
#         json_file,
#         "w",
#         encoding="utf-8"
#     ) as file:

#         json.dump(
#             json_data,
#             file,
#             indent=4,
#             ensure_ascii=False
#         )

#     return text_file, json_file, processed_file


# # --------------------------------------------------
# # 10. DISPLAY RESULTS
# # --------------------------------------------------

# def display_results(best_candidate):

#     print("\n" + "=" * 60)
#     print("OCR RESULTS")
#     print("=" * 60)

#     print(
#         f"\nSelected orientation: "
#         f"{best_candidate['angle']} degrees"
#     )

#     print(
#         f"OCR score: {best_candidate['score']}"
#     )

#     print("\nExtracted text:\n")

#     if not best_candidate["lines"]:
#         print("No text detected.")
#         return

#     for line in best_candidate["lines"]:

#         print(
#             f"{line['text']} "
#             f"(Confidence: {line['confidence']:.2f})"
#         )


# # --------------------------------------------------
# # 11. MAIN PROCESSING FUNCTION
# # --------------------------------------------------

# def process_image(image_path):

#     print("\nLoading image...")

#     original_image = load_image(
#         image_path
#     )

#     print(
#         f"Image dimensions: "
#         f"{original_image.shape[1]} x "
#         f"{original_image.shape[0]}"
#     )

#     best_candidate, candidates = find_best_orientation(
#         original_image
#     )

#     text_file, json_file, processed_file = save_results(
#         image_path,
#         best_candidate,
#         candidates
#     )

#     display_results(
#         best_candidate
#     )

#     print("\nFiles saved successfully:")

#     print(f"Text output: {text_file}")
#     print(f"JSON output: {json_file}")
#     print(f"Corrected image: {processed_file}")


# # --------------------------------------------------
# # 12. PROGRAM ENTRY POINT
# # --------------------------------------------------

# if __name__ == "__main__":

#     if len(sys.argv) < 2:

#         print(
#             "\nUsage:\n"
#             "python main.py images/original/sample_label.jpg"
#         )

#         sys.exit(1)

#     image_path = sys.argv[1]

#     try:

#         process_image(image_path)

#     except Exception as error:

#         print("\nError while processing image:")
#         print(error)

#         sys.exit(1)






# import cv2
# import json
# import re
# import argparse
# import numpy as np

# from pathlib import Path
# from PIL import Image, ImageOps
# from paddleocr import PaddleOCR


# # --------------------------------------------------
# # CONFIGURATION
# # --------------------------------------------------

# BASE_DIR = Path(__file__).resolve().parent

# ORIGINAL_DIR = BASE_DIR / "images" / "original"
# PROCESSED_DIR = BASE_DIR / "images" / "processed"
# OUTPUT_DIR = BASE_DIR / "output"

# for folder in [ORIGINAL_DIR, PROCESSED_DIR, OUTPUT_DIR]:
#     folder.mkdir(parents=True, exist_ok=True)


# ocr = PaddleOCR(
#     use_angle_cls=True,
#     lang="en",
#     use_gpu=False
# )


# # Known field names. This list can be expanded as we
# # encounter more supplier label formats.
# KNOWN_KEYS = [
#     "PART NO", "PART NUMBER", "P/N",
#     "MFG P/N", "MFG PN", "MFG PART NO",
#     "MOUSER P/N", "SUPPLIER P/N",
#     "QUANTITY", "QTY",
#     "DESCRIPTION", "DESC",
#     "SUPPLIER", "MANUFACTURER",
#     "BATCH NO", "LOT NO", "SUP LOT NO",
#     "SERIAL NO", "S/N",
#     "PO NO", "PO NUMBER", "CUST PO",
#     "LINE ITEM", "INVOICE NO",
#     "DATE", "COO",
#     "STORAGE LOC", "STORAGE LOCATION",
#     "GRIN NO", "GRN NO"
# ]


# # --------------------------------------------------
# # IMAGE LOADING AND PREPROCESSING
# # --------------------------------------------------

# def load_image(image_path):
#     image = Image.open(image_path)
#     image = ImageOps.exif_transpose(image)
#     image = image.convert("RGB")

#     return cv2.cvtColor(
#         np.array(image),
#         cv2.COLOR_RGB2BGR
#     )


# def preprocess_image(image):
#     gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

#     # Enlarge image to improve OCR readability.
#     resized = cv2.resize(
#         gray,
#         None,
#         fx=2,
#         fy=2,
#         interpolation=cv2.INTER_CUBIC
#     )

#     denoised = cv2.bilateralFilter(
#         resized, 9, 75, 75
#     )

#     clahe = cv2.createCLAHE(
#         clipLimit=2.0,
#         tileGridSize=(8, 8)
#     )

#     enhanced = clahe.apply(denoised)

#     return cv2.cvtColor(
#         enhanced,
#         cv2.COLOR_GRAY2BGR
#     )


# # --------------------------------------------------
# # ROTATION
# # --------------------------------------------------

# def rotate_image(image, angle):
#     if angle == 0:
#         return image.copy()

#     if angle == 90:
#         return cv2.rotate(
#             image, cv2.ROTATE_90_CLOCKWISE
#         )

#     if angle == 180:
#         return cv2.rotate(
#             image, cv2.ROTATE_180
#         )

#     if angle == 270:
#         return cv2.rotate(
#             image, cv2.ROTATE_90_COUNTERCLOCKWISE
#         )


# # --------------------------------------------------
# # OCR RESULT NORMALIZATION
# # --------------------------------------------------

# def run_ocr(image):
#     result = ocr.ocr(image, cls=True)

#     extracted = []

#     if not result:
#         return extracted

#     for page in result:
#         if not page:
#             continue

#         for item in page:
#             try:
#                 box = item[0]
#                 text = item[1][0]
#                 confidence = float(item[1][1])

#                 points = np.array(box, dtype=float)

#                 x_min = float(points[:, 0].min())
#                 y_min = float(points[:, 1].min())
#                 x_max = float(points[:, 0].max())
#                 y_max = float(points[:, 1].max())

#                 extracted.append({
#                     "text": text.strip(),
#                     "confidence": round(confidence, 4),
#                     "bounding_box": points.tolist(),
#                     "x_center": (x_min + x_max) / 2,
#                     "y_center": (y_min + y_max) / 2,
#                     "width": x_max - x_min,
#                     "height": y_max - y_min
#                 })

#             except (IndexError, TypeError, ValueError):
#                 continue

#     return extracted


# # --------------------------------------------------
# # ORIENTATION SCORING
# # --------------------------------------------------

# def orientation_score(lines):
#     if not lines:
#         return 0

#     confidences = [
#         item["confidence"] for item in lines
#     ]

#     # Text normally reads horizontally after rotation.
#     horizontal_count = sum(
#         1 for item in lines
#         if item["width"] >= item["height"]
#     )

#     horizontal_ratio = horizontal_count / len(lines)
#     average_confidence = np.mean(confidences)

#     return (
#         len(lines) * 0.05
#         + average_confidence
#         + horizontal_ratio * 2
#     )


# def detect_best_orientation(image):
#     comparisons = []
#     best_result = None
#     best_score = -1

#     for angle in [0, 90, 180, 270]:

#         rotated = rotate_image(image, angle)
#         processed = preprocess_image(rotated)

#         lines = run_ocr(processed)
#         score = orientation_score(lines)

#         comparisons.append({
#             "angle": angle,
#             "score": round(float(score), 4),
#             "line_count": len(lines)
#         })

#         if score > best_score:
#             best_score = score

#             best_result = {
#                 "angle": angle,
#                 "image": rotated,
#                 "processed": processed,
#                 "lines": lines
#             }

#     return best_result, comparisons


# # --------------------------------------------------
# # KEY DETECTION
# # --------------------------------------------------

# def normalize_text(text):
#     text = text.upper().strip()
#     text = re.sub(r"\s+", " ", text)
#     return text


# def identify_key(text):
#     normalized = normalize_text(text)

#     # Explicit key:value in one OCR block.
#     if ":" in normalized:
#         possible_key = normalized.split(":", 1)[0].strip()

#         for key in KNOWN_KEYS:
#             if possible_key == key:
#                 return key

#     # Key detected as a separate text block.
#     cleaned = normalized.rstrip(" :")

#     for key in KNOWN_KEYS:
#         if cleaned == key:
#             return key

#     return None


# def split_inline_key_value(text):
#     """
#     Example:
#         INVOICE NO:678/2025-2026

#     Returns:
#         ("INVOICE NO", "678/2025-2026")
#     """

#     if ":" not in text:
#         return None

#     key_part, value_part = text.split(":", 1)

#     key = identify_key(key_part + ":")

#     if key and value_part.strip():
#         return key, value_part.strip()

#     return None


# # --------------------------------------------------
# # GEOMETRY HELPERS
# # --------------------------------------------------

# def vertical_overlap(a, b):
#     top = max(
#         a["y_center"] - a["height"] / 2,
#         b["y_center"] - b["height"] / 2
#     )

#     bottom = min(
#         a["y_center"] + a["height"] / 2,
#         b["y_center"] + b["height"] / 2
#     )

#     overlap = max(0, bottom - top)

#     smaller_height = max(
#         1,
#         min(a["height"], b["height"])
#     )

#     return overlap / smaller_height


# def horizontal_overlap(a, b):
#     left = max(
#         a["x_center"] - a["width"] / 2,
#         b["x_center"] - b["width"] / 2
#     )

#     right = min(
#         a["x_center"] + a["width"] / 2,
#         b["x_center"] + b["width"] / 2
#     )

#     overlap = max(0, right - left)

#     smaller_width = max(
#         1,
#         min(a["width"], b["width"])
#     )

#     return overlap / smaller_width


# # --------------------------------------------------
# # KEY-VALUE EXTRACTION
# # --------------------------------------------------

# def extract_fields(lines):
#     fields = []
#     used_values = set()
#     key_indices = set()

#     # First pass: identify keys and inline values.
#     for index, item in enumerate(lines):

#         inline = split_inline_key_value(item["text"])

#         if inline:
#             key, value = inline

#             fields.append({
#                 "key": key,
#                 "value": value,
#                 "method": "inline",
#                 "key_confidence": item["confidence"],
#                 "value_confidence": item["confidence"]
#             })

#             used_values.add(index)
#             key_indices.add(index)
#             continue

#         key = identify_key(item["text"])

#         if key:
#             key_indices.add(index)

#     # Second pass: match separate key and value blocks.
#     for key_index in key_indices:

#         if key_index in used_values:
#             continue

#         key_item = lines[key_index]
#         key_name = identify_key(key_item["text"])

#         if not key_name:
#             continue

#         candidates = []

#         for value_index, value_item in enumerate(lines):

#             if value_index == key_index:
#                 continue

#             if value_index in key_indices:
#                 continue

#             if value_index in used_values:
#                 continue

#             dx = value_item["x_center"] - key_item["x_center"]
#             dy = value_item["y_center"] - key_item["y_center"]

#             # Candidate to the right on the same row.
#             same_row = (
#                 dx > 0
#                 and vertical_overlap(key_item, value_item) >= 0.35
#             )

#             # Candidate below the key in the same column.
#             below = (
#                 dy > 0
#                 and horizontal_overlap(key_item, value_item) >= 0.35
#             )

#             if same_row:
#                 distance = (
#                     abs(dy) * 2
#                     + dx * 0.5
#                 )
#                 method = "right"

#             elif below:
#                 distance = (
#                     abs(dx) * 2
#                     + dy * 0.5
#                 )
#                 method = "below"

#             else:
#                 continue

#             # Avoid matching very distant text.
#             max_distance = max(
#                 150,
#                 key_item["width"] * 3,
#                 key_item["height"] * 3
#             )

#             if distance <= max_distance:
#                 candidates.append((
#                     distance,
#                     value_index,
#                     method
#                 ))

#         if candidates:
#             candidates.sort(key=lambda x: x[0])

#             distance, value_index, method = candidates[0]

#             value_item = lines[value_index]

#             fields.append({
#                 "key": key_name,
#                 "value": value_item["text"],
#                 "method": method,
#                 "key_confidence": key_item["confidence"],
#                 "value_confidence": value_item["confidence"]
#             })

#             used_values.add(value_index)

#     return fields, key_indices, used_values


# # --------------------------------------------------
# # FINAL STRUCTURING
# # --------------------------------------------------

# def structure_ocr_output(lines):

#     fields, key_indices, used_values = extract_fields(lines)

#     unmatched = []

#     for index, item in enumerate(lines):
#         if index not in used_values and index not in key_indices:
#             unmatched.append({
#                 "text": item["text"],
#                 "confidence": item["confidence"],
#                 "bounding_box": item["bounding_box"]
#             })

#     if fields and unmatched:
#         label_type = "mixed"
#     elif fields:
#         label_type = "structured"
#     else:
#         label_type = "unstructured"

#     return {
#         "type": label_type,
#         "fields": fields,
#         "text_blocks": unmatched
#     }


# # --------------------------------------------------
# # SAVE OUTPUT
# # --------------------------------------------------

# def process_image(image_path):

#     image = load_image(image_path)

#     best, comparisons = detect_best_orientation(image)

#     if best is None:
#         raise RuntimeError("OCR could not process the image.")

#     selected_image = best["image"]
#     processed_image = best["processed"]
#     lines = best["lines"]

#     structured = structure_ocr_output(lines)

#     image_name = Path(image_path).stem

#     cv2.imwrite(
#         str(PROCESSED_DIR / f"{image_name}_processed.jpg"),
#         processed_image
#     )

#     output = {
#         "source_image": Path(image_path).name,
#         "selected_orientation_degrees": best["angle"],
#         "orientation_comparison": comparisons,

#         # Preserve every OCR result, even if parsing fails.
#         "raw_ocr": [
#             {
#                 "text": item["text"],
#                 "confidence": item["confidence"],
#                 "bounding_box": item["bounding_box"]
#             }
#             for item in lines
#         ],

#         "structured_output": structured
#     }

#     output_path = OUTPUT_DIR / f"{image_name}.json"

#     with open(output_path, "w", encoding="utf-8") as file:
#         json.dump(
#             output,
#             file,
#             indent=4,
#             ensure_ascii=False
#         )

#     text_path = OUTPUT_DIR / f"{image_name}.txt"

#     with open(text_path, "w", encoding="utf-8") as file:
#         for item in lines:
#             file.write(
#                 f'{item["text"]} '
#                 f'(confidence: {item["confidence"]})\n'
#             )

#     print("\nOCR PROCESSING COMPLETE")
#     print("-----------------------")
#     print("Image:", Path(image_path).name)
#     print("Selected orientation:", best["angle"])
#     print("Detected text blocks:", len(lines))
#     print("Label type:", structured["type"])

#     print("\nEXTRACTED FIELDS")

#     for field in structured["fields"]:
#         print(
#             f'{field["key"]}: {field["value"]} '
#             f'[{field["method"]}]'
#         )

#     print("\nUNMATCHED TEXT")

#     for block in structured["text_blocks"]:
#         print(block["text"])

#     print("\nSaved JSON:", output_path)
#     print("Saved TXT:", text_path)


# # --------------------------------------------------
# # MAIN
# # --------------------------------------------------

# if __name__ == "__main__":

#     parser = argparse.ArgumentParser(
#         description="PCB component label OCR"
#     )

#     parser.add_argument(
#         "image",
#         help="Path to the label image"
#     )

#     args = parser.parse_args()

#     image_path = Path(args.image)

#     if not image_path.exists():
#         print("Error: Image not found:", image_path)

#     else:
#         try:
#             process_image(image_path)

#         except Exception as error:
#             print("Processing failed:", error)








import argparse
from collections import deque
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Load .env before importing modules that read GEMINI_API_KEY / GEMINI_API_KEY_*
load_dotenv()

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

    print(
        f"BOM Match: {bom_status['status']} | "
        f"Row: {bom_status.get('matched_row')} | "
        f"Part: {bom_status.get('matched_part_number')}{qty_info} | "
        f"Tick: {bom_status.get('tick_state')} (Written: {bom_status.get('tick_written')})"
    )


def _process_single_image(
    image_path: Path,
    args: argparse.Namespace,
    output_root: Path,
    matcher: Any,
    local_pipeline_fn: Any = None,
) -> dict[str, Any]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")

    if args.engine == "gemini":
        result = extract_with_gemini(image_path, model=args.model)
        saved_path = _save_json(
            target_dir=output_root / "gemini",
            filename=f"{image_path.stem}_gemini_{stamp}.json",
            payload={
                "engine": "gemini",
                "model": args.model,
                "source_image": str(image_path),
                "saved_at_utc": datetime.now(timezone.utc).isoformat(),
                "result": _make_serializable(result),
            },
        )
        bom_status = (
            matcher.match_and_mark(scan_result=result, interactive=not args.no_confirm)
            if matcher is not None
            else None
        )

        if not args.json:
            print(f"Engine: {result['engine']} ({result['model']})")
            print(f"Saved To: {saved_path}")
            print(
                f"Needs Review: {result.get('needs_review')} "
                f"({result.get('review_reason') or 'none'})"
            )
            print("Entries:")
            for item in result.get("entries") or []:
                print(f"  {item.get('key')}: {item.get('value')}")
            print("Raw Lines:")
            for line in result.get("raw_lines") or []:
                print(f"  - {line}")
            _print_bom_summary(bom_status)

        out = {**result, "source_image": str(image_path), "saved_to": str(saved_path)}
        if bom_status is not None:
            out["bom_match"] = bom_status
        return out

    local_result = local_pipeline_fn(image_path)
    saved_path = _save_json(
        target_dir=output_root / "local",
        filename=f"{image_path.stem}_local_{stamp}.json",
        payload={
            "engine": "local",
            "model": None,
            "source_image": str(image_path),
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            "result": _make_serializable(local_result),
        },
    )
    bom_status = (
        matcher.match_and_mark(scan_result=local_result, interactive=not args.no_confirm)
        if matcher is not None
        else None
    )

    if not args.json:
        print("Engine: local")
        print(f"Saved To: {saved_path}")
        _print_bom_summary(bom_status)

    out = {
        "engine": "local",
        "source_image": str(image_path),
        "result": _make_serializable(local_result),
        "saved_to": str(saved_path),
    }
    if bom_status is not None:
        out["bom_match"] = bom_status
    return out


def main() -> None:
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
        default="output",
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
            if isinstance(bom_info, dict) and bom_info.get("tick_written"):
                bom_updated_count += 1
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
            f"{bom_updated_count} BOM rows updated, {error_count} errors."
        )

    if error_count > 0 and processed_count == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()