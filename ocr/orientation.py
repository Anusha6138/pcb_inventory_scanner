
import numpy as np

from config import ROTATION_ANGLES
from ocr.preprocessing import preprocess_image, rotate_image
from ocr.engine import run_ocr


def orientation_score(lines):
    if not lines:
        return 0

    confidences = [
        item["confidence"] for item in lines
    ]

    horizontal_count = sum(
        1 for item in lines
        if item["width"] >= item["height"]
    )

    horizontal_ratio = horizontal_count / len(lines)
    average_confidence = np.mean(confidences)

    return (
        len(lines) * 0.05
        + average_confidence
        + horizontal_ratio * 2
    )


def detect_best_orientation(image):
    comparisons = []
    best_result = None
    best_score = -1

    for angle in ROTATION_ANGLES:
        rotated = rotate_image(image, angle)
        processed = preprocess_image(rotated)

        lines = run_ocr(processed)
        score = orientation_score(lines)

        comparisons.append({
            "angle": angle,
            "score": round(float(score), 4),
            "line_count": len(lines)
        })

        if score > best_score:
            best_score = score

            best_result = {
                "angle": angle,
                "image": rotated,
                "processed": processed,
                "lines": lines
            }

    return best_result, comparisons
