# import re

# from ocr.barcode_detection import (
#     detect_barcode_regions,
#     find_text_between_barcodes,
# )


# def normalize_text(text):
#     text = " ".join(text.upper().strip().split())
#     return text


# def split_inline_key_value(text):
#     """
#     Split a single text item containing ':' into (key, value)
#     without assuming any specific key names.
#     """
#     if ":" not in text:
#         return None

#     key, value = text.split(":", 1)
#     key = normalize_text(key)
#     value = value.strip()

#     if not key or not value:
#         return None

#     return key, value


# def is_key_block(text):
#     """
#     Treat a standalone text item ending with ':' as a key block.
#     """
#     return text.strip().endswith(":")


# def looks_like_box_key(text):
#     """
#     Heuristic for a short label/header box in a table/grid
#     without hardcoding field names.
#     """
#     cleaned = normalize_text(text).rstrip(":").strip()
#     if not cleaned:
#         return False

#     # Keys are typically short labels (e.g., PN, MFR PN, COO, ROHS, QUANTITY)
#     if len(cleaned) > 16 or len(cleaned) < 2:
#         return False

#     # Order/invoice/sales-order IDs and numeric values are not keys
#     if "#" in cleaned or cleaned[0].isdigit():
#         return False

#     # Reject codes that look like part numbers or serial/lot numbers (contain digits)
#     if any(ch.isdigit() for ch in cleaned):
#         return False

#     # Reject long multi-word strings
#     if len(cleaned.split()) > 3:
#         return False

#     return bool(re.fullmatch(r"[A-Z][A-Z /.-]*", cleaned))


# def vertical_overlap(a, b):
#     top = max(
#         a["y_center"] - a["height"] / 2,
#         b["y_center"] - b["height"] / 2,
#     )
#     bottom = min(
#         a["y_center"] + a["height"] / 2,
#         b["y_center"] + b["height"] / 2,
#     )
#     overlap = max(0, bottom - top)
#     smaller_height = max(1, min(a["height"], b["height"]))
#     return overlap / smaller_height


# def horizontal_overlap(a, b):
#     left = max(
#         a["x_center"] - a["width"] / 2,
#         b["x_center"] - b["width"] / 2,
#     )
#     right = min(
#         a["x_center"] + a["width"] / 2,
#         b["x_center"] + b["width"] / 2,
#     )
#     overlap = max(0, right - left)
#     smaller_width = max(1, min(a["width"], b["width"]))
#     return overlap / smaller_width


# def sort_in_reading_order(lines, row_tolerance_ratio=0.6):
#     """
#     Arrange raw OCR text items into top-to-bottom rows,
#     and left-to-right order within each row, using only
#     detected box coordinates.
#     """
#     if not lines:
#         return []

#     valid_lines = [
#         item for item in lines
#         if item.get("text", "").strip()
#     ]
#     if not valid_lines:
#         return []

#     by_y = sorted(
#         valid_lines,
#         key=lambda item: (item["y_center"], item["x_center"]),
#     )

#     rows = []
#     for item in by_y:
#         placed = False
#         for row in rows:
#             anchor = row["anchor"]
#             tol = max(
#                 10.0,
#                 min(item["height"], anchor["height"]) * row_tolerance_ratio,
#             )
#             if abs(item["y_center"] - anchor["y_center"]) <= tol:
#                 row["items"].append(item)
#                 row["anchor"] = {
#                     "y_center": sum(x["y_center"] for x in row["items"]) / len(row["items"]),
#                     "height": sum(x["height"] for x in row["items"]) / len(row["items"]),
#                 }
#                 placed = True
#                 break

#         if not placed:
#             rows.append({
#                 "anchor": {
#                     "y_center": item["y_center"],
#                     "height": item["height"],
#                 },
#                 "items": [item],
#             })

#     rows.sort(key=lambda r: r["anchor"]["y_center"])

#     ordered = []
#     for row in rows:
#         row_items = sorted(row["items"], key=lambda x: x["x_center"])
#         ordered.extend(row_items)

#     return ordered


# def group_into_readable_lines(lines, row_tolerance_ratio=0.6):
#     """
#     Combine spatially aligned text items into human-readable
#     lines in reading order without altering or filtering text.
#     """
#     ordered = sort_in_reading_order(lines, row_tolerance_ratio=row_tolerance_ratio)
#     if not ordered:
#         return []

#     grouped_rows = []
#     for item in ordered:
#         placed = False
#         for group in grouped_rows:
#             ref = group[-1]
#             tol = max(
#                 10.0,
#                 min(item["height"], ref["height"]) * row_tolerance_ratio,
#             )
#             if abs(item["y_center"] - ref["y_center"]) <= tol:
#                 group.append(item)
#                 placed = True
#                 break
#         if not placed:
#             grouped_rows.append([item])

#     readable_lines = []
#     for group in grouped_rows:
#         group.sort(key=lambda x: x["x_center"])
#         line_text = " ".join(x["text"].strip() for x in group if x["text"].strip())
#         if line_text:
#             readable_lines.append(line_text)

#     return readable_lines


# def extract_fields(lines):
#     """
#     Arrange text items into key-value pairs from:
#     1. Inline ':' key-value strings
#     2. Standalone blocks ending with ':' and their right-aligned value
#     3. Adjacent horizontal boxes/cells on the same row
#     4. Vertically stacked boxes (header above value)
#     """
#     ordered_lines = sort_in_reading_order(lines)
#     fields = {}

#     key_indices = set()
#     used_value_indices = set()

#     # Pass 1: inline ':' pairs and explicit ':' key blocks
#     for index, item in enumerate(ordered_lines):
#         text = item["text"].strip()
#         inline = split_inline_key_value(text)

#         if inline:
#             key, value = inline
#             if key not in fields:
#                 fields[key] = value
#             key_indices.add(index)
#             used_value_indices.add(index)
#         elif is_key_block(text):
#             key_indices.add(index)

#     # Pass 2: explicit ':' key blocks -> nearest value to the right on same row
#     for key_index in sorted(key_indices):
#         if key_index in used_value_indices:
#             continue

#         key_item = ordered_lines[key_index]
#         key_name = normalize_text(key_item["text"].rstrip(":").strip())
#         if not key_name:
#             continue

#         candidates = []
#         for value_index, value_item in enumerate(ordered_lines):
#             if value_index == key_index:
#                 continue
#             if value_index in key_indices:
#                 continue
#             if value_index in used_value_indices:
#                 continue

#             dx = value_item["x_center"] - key_item["x_center"]
#             overlap = vertical_overlap(key_item, value_item)

#             if dx <= 0 or overlap < 0.35:
#                 continue

#             max_distance = max(
#                 350,
#                 key_item["width"] * 5,
#                 key_item["height"] * 5,
#             )

#             if dx <= max_distance:
#                 candidates.append((dx, value_index))

#         if not candidates:
#             continue

#         candidates.sort(key=lambda item: item[0])
#         _, value_index = candidates[0]
#         value_item = ordered_lines[value_index]

#         if key_name not in fields:
#             fields[key_name] = value_item["text"].strip()
#         used_value_indices.add(value_index)

#     # Pass 3: horizontal adjacent boxes without colons on the same row
#     for idx, item in enumerate(ordered_lines):
#         if idx in key_indices or idx in used_value_indices:
#             continue

#         raw_text = item["text"].strip()
#         if not looks_like_box_key(raw_text):
#             continue

#         key_name = normalize_text(raw_text.rstrip(":").strip())
#         if not key_name or key_name in fields:
#             continue

#         item_right = item["x_center"] + item["width"] / 2

#         best_match = None
#         best_gap = None

#         for cand_idx, cand in enumerate(ordered_lines):
#             if cand_idx == idx:
#                 continue
#             if cand_idx in key_indices or cand_idx in used_value_indices:
#                 continue

#             cand_left = cand["x_center"] - cand["width"] / 2
#             gap = cand_left - item_right
#             overlap = vertical_overlap(item, cand)

#             if overlap < 0.4 or gap < -10 or gap > max(400, item["height"] * 10):
#                 continue

#             if best_gap is None or gap < best_gap:
#                 best_gap = gap
#                 best_match = cand_idx

#         if best_match is not None:
#             fields[key_name] = ordered_lines[best_match]["text"].strip()
#             key_indices.add(idx)
#             used_value_indices.add(best_match)

#     # Pass 4: vertically stacked boxes (key above value, e.g., Quantity / 100)
#     for idx, item in enumerate(ordered_lines):
#         if idx in key_indices or idx in used_value_indices:
#             continue

#         raw_text = item["text"].strip()
#         if not looks_like_box_key(raw_text):
#             continue

#         key_name = normalize_text(raw_text.rstrip(":").strip())
#         if not key_name or key_name in fields:
#             continue

#         item_bottom = item["y_center"] + item["height"] / 2

#         best_match = None
#         best_vgap = None

#         for cand_idx, cand in enumerate(ordered_lines):
#             if cand_idx == idx:
#                 continue
#             if cand_idx in key_indices or cand_idx in used_value_indices:
#                 continue

#             cand_top = cand["y_center"] - cand["height"] / 2
#             vgap = cand_top - item_bottom
#             h_overlap = horizontal_overlap(item, cand)

#             if h_overlap < 0.3 or vgap < -5 or vgap > max(120, item["height"] * 3):
#                 continue

#             if best_vgap is None or vgap < best_vgap:
#                 best_vgap = vgap
#                 best_match = cand_idx

#         if best_match is not None:
#             fields[key_name] = ordered_lines[best_match]["text"].strip()
#             key_indices.add(idx)
#             used_value_indices.add(best_match)

#     return fields


# def extract_spatial_part_number(lines, image):
#     """
#     Optional spatial helper to inspect text located between
#     detected horizontal barcode regions.
#     """
#     barcode_regions = detect_barcode_regions(image)
#     candidate = find_text_between_barcodes(lines, barcode_regions)

#     if candidate is None:
#         return None

#     text = candidate["text"].strip()
#     return text if text else None


# def arrange_extracted_text(lines, image=None):
#     """
#     Return all extracted text arranged in reading order,
#     grouped lines, key-value pairs, and optional
#     barcode-region text.
#     """
#     ordered_items = sort_in_reading_order(lines)
#     readable_lines = group_into_readable_lines(lines)
#     fields = extract_fields(lines)
#     between_barcodes = (
#         extract_spatial_part_number(lines, image)
#         if image is not None
#         else None
#     )

#     return {
#         "ordered_texts": [item["text"].strip() for item in ordered_items],
#         "readable_lines": readable_lines,
#         "fields": fields,
#         "text_between_barcodes": between_barcodes,
#     }



from ocr.barcode_detection import (
    detect_barcode_regions,
    find_text_between_barcodes,
)


def normalize_text(text):
    return " ".join(text.upper().strip().split())


def split_inline_key_value(text):
    """
    Split a single text item containing ':' into (key, value)
    without assuming any specific key names.
    """
    if ":" not in text:
        return None

    key, value = text.split(":", 1)
    key = normalize_text(key)
    value = value.strip()

    if not key or not value:
        return None

    return key, value


def is_key_block(text):
    """
    Treat a standalone text item ending with ':' as a key block.
    """
    return text.strip().endswith(":")


def vertical_overlap(a, b):
    top = max(
        a["y_center"] - a["height"] / 2,
        b["y_center"] - b["height"] / 2,
    )
    bottom = min(
        a["y_center"] + a["height"] / 2,
        b["y_center"] + b["height"] / 2,
    )
    overlap = max(0, bottom - top)
    smaller_height = max(1, min(a["height"], b["height"]))
    return overlap / smaller_height


def sort_in_reading_order(lines, row_tolerance_ratio=0.6):
    """
    Arrange raw OCR text items into top-to-bottom rows,
    and left-to-right order within each row, using only
    detected box coordinates.
    """
    if not lines:
        return []

    valid_lines = [
        item for item in lines
        if item.get("text", "").strip()
    ]
    if not valid_lines:
        return []

    by_y = sorted(
        valid_lines,
        key=lambda item: (item["y_center"], item["x_center"]),
    )

    rows = []
    for item in by_y:
        placed = False
        for row in rows:
            anchor = row["anchor"]
            tol = max(
                10.0,
                min(item["height"], anchor["height"]) * row_tolerance_ratio,
            )
            if abs(item["y_center"] - anchor["y_center"]) <= tol:
                row["items"].append(item)
                row["anchor"] = {
                    "y_center": sum(x["y_center"] for x in row["items"]) / len(row["items"]),
                    "height": sum(x["height"] for x in row["items"]) / len(row["items"]),
                }
                placed = True
                break

        if not placed:
            rows.append({
                "anchor": {
                    "y_center": item["y_center"],
                    "height": item["height"],
                },
                "items": [item],
            })

    rows.sort(key=lambda r: r["anchor"]["y_center"])

    ordered = []
    for row in rows:
        row_items = sorted(row["items"], key=lambda x: x["x_center"])
        ordered.extend(row_items)

    return ordered


def group_into_readable_lines(lines, row_tolerance_ratio=0.6):
    """
    Combine spatially aligned text items into human-readable
    lines in reading order without altering or filtering text.
    """
    ordered = sort_in_reading_order(lines, row_tolerance_ratio=row_tolerance_ratio)
    if not ordered:
        return []

    grouped_rows = []
    for item in ordered:
        placed = False
        for group in grouped_rows:
            ref = group[-1]
            tol = max(
                10.0,
                min(item["height"], ref["height"]) * row_tolerance_ratio,
            )
            if abs(item["y_center"] - ref["y_center"]) <= tol:
                group.append(item)
                placed = True
                break
        if not placed:
            grouped_rows.append([item])

    readable_lines = []
    for group in grouped_rows:
        group.sort(key=lambda x: x["x_center"])
        line_text = " ".join(x["text"].strip() for x in group if x["text"].strip())
        if line_text:
            readable_lines.append(line_text)

    return readable_lines


def extract_fields(lines):
    """
    Arrange text items into key-value pairs only from explicit
    ':' delimiters (inline 'key:value' or 'key:' with a value to
    the right on the same row).
    """
    ordered_lines = sort_in_reading_order(lines)
    fields = {}

    key_indices = set()
    used_value_indices = set()

    for index, item in enumerate(ordered_lines):
        text = item["text"].strip()
        inline = split_inline_key_value(text)

        if inline:
            key, value = inline
            if key not in fields:
                fields[key] = value
            key_indices.add(index)
            used_value_indices.add(index)
        elif is_key_block(text):
            key_indices.add(index)

    for key_index in sorted(key_indices):
        if key_index in used_value_indices:
            continue

        key_item = ordered_lines[key_index]
        key_name = normalize_text(key_item["text"].rstrip(":").strip())
        if not key_name:
            continue

        candidates = []
        for value_index, value_item in enumerate(ordered_lines):
            if value_index == key_index:
                continue
            if value_index in key_indices:
                continue
            if value_index in used_value_indices:
                continue

            dx = value_item["x_center"] - key_item["x_center"]
            overlap = vertical_overlap(key_item, value_item)

            if dx <= 0 or overlap < 0.35:
                continue

            max_distance = max(
                350,
                key_item["width"] * 5,
                key_item["height"] * 5,
            )

            if dx <= max_distance:
                candidates.append((dx, value_index))

        if not candidates:
            continue

        candidates.sort(key=lambda item: item[0])
        _, value_index = candidates[0]
        value_item = ordered_lines[value_index]

        if key_name not in fields:
            fields[key_name] = value_item["text"].strip()
        used_value_indices.add(value_index)

    return fields


def extract_spatial_part_number(lines, image):
    """
    Optional spatial helper to inspect text located between
    detected horizontal barcode regions.
    """
    barcode_regions = detect_barcode_regions(image)
    candidate = find_text_between_barcodes(lines, barcode_regions)

    if candidate is None:
        return None

    text = candidate["text"].strip()
    return text if text else None


def arrange_extracted_text(lines, image=None):
    """
    Return all extracted text arranged in reading order,
    grouped lines, colon-based key-value pairs, and optional
    barcode-region text.
    """
    ordered_items = sort_in_reading_order(lines)
    readable_lines = group_into_readable_lines(lines)
    fields = extract_fields(lines)
    between_barcodes = (
        extract_spatial_part_number(lines, image)
        if image is not None
        else None
    )

    return {
        "ordered_texts": [item["text"].strip() for item in ordered_items],
        "readable_lines": readable_lines,
        "fields": fields,
        "text_between_barcodes": between_barcodes,
    }