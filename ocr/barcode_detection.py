
import cv2
import numpy as np


def detect_barcode_regions(image):
    """
    Detect horizontal barcode-like regions using
    vertical edge patterns and morphological operations.

    Returns:
        List of bounding boxes:
        [{"x": ..., "y": ..., "width": ..., "height": ...}]
    """

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Highlight vertical edges, which are common in
    # barcodes made of vertical black and white lines.
    gradient = cv2.Sobel(
        gray,
        cv2.CV_32F,
        1,
        0,
        ksize=-1
    )

    gradient = cv2.convertScaleAbs(gradient)

    # Reduce noise.
    blurred = cv2.GaussianBlur(
        gradient,
        (9, 9),
        0
    )

    _, threshold = cv2.threshold(
        blurred,
        0,
        255,
        cv2.THRESH_BINARY | cv2.THRESH_OTSU
    )

    # Join nearby vertical barcode bars horizontally.
    height, width = gray.shape

    kernel_width = max(15, width // 30)

    kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (kernel_width, 5)
    )

    closed = cv2.morphologyEx(
        threshold,
        cv2.MORPH_CLOSE,
        kernel
    )

    closed = cv2.erode(
        closed,
        None,
        iterations=2
    )

    closed = cv2.dilate(
        closed,
        None,
        iterations=2
    )

    contours, _ = cv2.findContours(
        closed,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    regions = []

    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)

        aspect_ratio = w / max(h, 1)
        area = w * h

        # Initial geometric filters. These may need
        # adjustment for your actual label dimensions.
        if (
            aspect_ratio >= 2.0
            and w >= width * 0.08
            and h >= height * 0.015
            and area >= 500
        ):
            regions.append({
                "x": x,
                "y": y,
                "width": w,
                "height": h
            })

    regions.sort(key=lambda region: region["y"])

    return regions


def find_text_between_barcodes(lines, barcode_regions):
    """
    Find OCR text located vertically between two
    barcode regions that overlap horizontally.

    Returns:
        Candidate OCR text block or None.
    """

    candidates = []

    for i, upper in enumerate(barcode_regions):

        upper_bottom = upper["y"] + upper["height"]

        for lower in barcode_regions[i + 1:]:

            lower_top = lower["y"]

            # The lower barcode must be below the upper one.
            if lower_top <= upper_bottom:
                continue

            # Check horizontal overlap between barcodes.
            overlap_left = max(
                upper["x"],
                lower["x"]
            )

            overlap_right = min(
                upper["x"] + upper["width"],
                lower["x"] + lower["width"]
            )

            overlap_width = overlap_right - overlap_left

            if overlap_width <= 0:
                continue

            gap_height = lower_top - upper_bottom

            # Ignore unusually large gaps.
            if gap_height <= 0:
                continue

            for line in lines:
                x = line["x_center"]
                y = line["y_center"]

                # Text must be vertically between the barcodes.
                if not (upper_bottom < y < lower_top):
                    continue

                # Text should lie in their shared horizontal area.
                if not (overlap_left <= x <= overlap_right):
                    continue

                # Keep candidates reasonably close to the
                # middle of the barcode gap.
                gap_center = (
                    upper_bottom + lower_top
                ) / 2

                vertical_distance = abs(y - gap_center)

                candidates.append({
                    "text": line["text"].strip(),
                    "confidence": line["confidence"],
                    "distance": vertical_distance,
                    "line": line
                })

    if not candidates:
        return None

    candidates.sort(key=lambda item: item["distance"])

    return candidates[0]
