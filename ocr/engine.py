
import numpy as np

from paddleocr import PaddleOCR

from config import OCR_LANGUAGE, USE_GPU


# Initialize OCR once when this module is imported.
ocr = PaddleOCR(
    use_angle_cls=True,
    lang=OCR_LANGUAGE,
    use_gpu=USE_GPU
)


def run_ocr(image):
    result = ocr.ocr(image, cls=True)

    extracted = []

    if not result:
        return extracted

    for page in result:
        if not page:
            continue

        for item in page:
            try:
                box = item[0]
                text = item[1][0]
                confidence = float(item[1][1])

                points = np.array(box, dtype=float)

                x_min = float(points[:, 0].min())
                y_min = float(points[:, 1].min())
                x_max = float(points[:, 0].max())
                y_max = float(points[:, 1].max())

                extracted.append({
                    "text": text.strip(),
                    "confidence": round(confidence, 4),
                    "bounding_box": points.tolist(),
                    "x_center": (x_min + x_max) / 2,
                    "y_center": (y_min + y_max) / 2,
                    "width": x_max - x_min,
                    "height": y_max - y_min
                })

            except (IndexError, TypeError, ValueError):
                continue

    return extracted
