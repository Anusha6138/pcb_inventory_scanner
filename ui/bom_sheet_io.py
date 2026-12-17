from __future__ import annotations

import re
from pathlib import Path
from typing import Any
import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

REC_COL_HEADER = "Received Quantity"
EXISTS_COL_HEADER = "Exists on Inventory"
SHORTAGE_COL_HEADER = "Shortage Quantity"


def _parse_num(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val) if val == val else None
    s = str(val).strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _format_scalar(val: Any) -> Any:
    if isinstance(val, float) and val == val and val.is_integer():
        return int(val)
    return val


MERGED_SECONDARY_CELL: tuple[int, int] = (-1, -1)


def _anchor_only_merged_map(ws) -> dict[tuple[int, int], tuple[int, int]]:
    """
    Map every cell in a merged range:
    - Top-left cell maps to itself so its value is read once.
    - Other cells in the same merge map to MERGED_SECONDARY_CELL (-1, -1)
      so merged text is not duplicated across columns or rows.
    """
    cell_map: dict[tuple[int, int], tuple[int, int]] = {}
    for merged_range in getattr(ws, "merged_cells", []).ranges:
        top_left = (merged_range.min_row, merged_range.min_col)
        for r in range(merged_range.min_row, merged_range.max_row + 1):
            for c in range(merged_range.min_col, merged_range.max_col + 1):
                cell_map[(r, c)] = top_left if (r, c) == top_left else MERGED_SECONDARY_CELL
    return cell_map


def _eval_formula(
    formula: str,
    row_idx: int,
    numeric_cells: dict[str, float],
) -> float | int | None:
    """Evaluate common Excel row formulas when cached values are missing."""
    expr = formula.strip()
    if not expr.startswith("="):
        return None
    body = expr[1:].strip()

    m_row = re.fullmatch(r"ROW\(\)\s*([+-]\s*\d+)?", body, re.IGNORECASE)
    if m_row:
        offset = int(m_row.group(1).replace(" ", "")) if m_row.group(1) else 0
        return row_idx + offset

    m_range_fn = re.fullmatch(
        r"(SUM|PRODUCT)\(([A-Z]+)(\d+):([A-Z]+)(\d+)\)", body, re.IGNORECASE
    )
    if m_range_fn:
        fn_name, start_col, r1, end_col, r2 = m_range_fn.groups()
        if r1 == r2:
            c1 = column_index_from_string(start_col.upper())
            c2 = column_index_from_string(end_col.upper())
            if c1 > c2:
                c1, c2 = c2, c1
            vals = [
                numeric_cells[f"{get_column_letter(c)}{r1}"]
                for c in range(c1, c2 + 1)
                if f"{get_column_letter(c)}{r1}" in numeric_cells
            ]
            if not vals:
                return None
            if fn_name.upper() == "SUM":
                return _format_scalar(sum(vals))
            prod = 1.0
            for v in vals:
                prod *= v
            return _format_scalar(prod)

    m_prod_list = re.fullmatch(r"PRODUCT\(([^()]+)\)", body, re.IGNORECASE)
    if m_prod_list:
        parts = [p.strip() for p in m_prod_list.group(1).split(",") if p.strip()]
        vals: list[float] = []
        for p in parts:
            ref = p.upper()
            if ref in numeric_cells:
                vals.append(numeric_cells[ref])
            else:
                num = _parse_num(p)
                if num is None:
                    return None
                vals.append(num)
        if vals:
            prod = 1.0
            for v in vals:
                prod *= v
            return _format_scalar(prod)

    def _replace_ref(match: re.Match) -> str:
        ref = match.group(0).replace("$", "").upper()
        if ref in numeric_cells:
            return str(numeric_cells[ref])
        return match.group(0)

    substituted = re.sub(r"\$?[A-Z]+\$?\d+\b", _replace_ref, body, flags=re.IGNORECASE)
    if re.fullmatch(r"[0-9+\-*/().\s]+", substituted):
        try:
            res = eval(substituted, {"__builtins__": {}}, {})
            if isinstance(res, (int, float)) and res == res:
                return _format_scalar(float(res))
        except Exception:
            return None

    return None


def _filter_bom_rows_structurally(
    rows: list[tuple[int, list[Any]]],
    num_cols: int,
) -> list[tuple[int, list[Any]]]:
    """
    Remove blank rows and trailing non-table blocks (notes, sign-offs, summaries)
    using structural row density rather than hardcoded keywords.
    """
    non_empty_rows = [
        (r_idx, vals)
        for r_idx, vals in rows
        if any(v is not None and str(v).strip() != "" for v in vals)
    ]
    if not non_empty_rows or num_cols <= 2:
        return non_empty_rows

    fill_counts = [
        sum(1 for v in vals if v is not None and str(v).strip() != "")
        for _, vals in non_empty_rows
    ]
    sorted_counts = sorted(fill_counts)
    median_fill = sorted_counts[len(sorted_counts) // 2]
    min_table_fill = max(2, int(round(median_fill * 0.55)))

    filtered: list[tuple[int, list[Any]]] = []
    confirmed_data_rows = 0

    for r_idx, vals in non_empty_rows:
        filled = sum(1 for v in vals if v is not None and str(v).strip() != "")
        if confirmed_data_rows >= 3 and filled < min_table_fill:
            break
        filtered.append((r_idx, vals))
        if filled >= min_table_fill:
            confirmed_data_rows += 1

    return filtered


def read_sheet_rows_formula_safe(
    bom_path: Path, sheet_name: str
) -> tuple[list[tuple[int, str]], list[tuple[int, list[Any]]]]:
    """
    Read sheet headers and rows using cached values (data_only=True) with a cell-by-cell
    fallback to formulas/raw values (data_only=False) so saving via openpyxl does not blank cells.
    """
    wb_val = openpyxl.load_workbook(bom_path, data_only=True)
    wb_raw = openpyxl.load_workbook(bom_path, data_only=False)

    try:
        ws_val = (
            wb_val[sheet_name]
            if sheet_name and sheet_name in wb_val.sheetnames
            else wb_val.active
        )
        ws_raw = (
            wb_raw[sheet_name]
            if sheet_name and sheet_name in wb_raw.sheetnames
            else wb_raw.active
        )

        merged_raw = _anchor_only_merged_map(ws_raw)
        merged_val = _anchor_only_merged_map(ws_val)

        def _raw_or_cached(r: int, c: int) -> Any:
            target_val = merged_val.get((r, c))
            if target_val == MERGED_SECONDARY_CELL:
                return ""
            vr, vc = target_val if target_val is not None else (r, c)
            cached = ws_val.cell(vr, vc).value
            if cached is not None:
                return _format_scalar(cached)

            target_raw = merged_raw.get((r, c))
            if target_raw == MERGED_SECONDARY_CELL:
                return ""
            rr, rc = target_raw if target_raw is not None else (r, c)
            return _format_scalar(ws_raw.cell(rr, rc).value)

        def _effective_cell(r: int, c: int, row_num_map: dict[str, float] | None = None) -> Any:
            target_val = merged_val.get((r, c))
            if target_val == MERGED_SECONDARY_CELL:
                return ""
            vr, vc = target_val if target_val is not None else (r, c)
            cached = ws_val.cell(vr, vc).value
            if cached is not None:
                return _format_scalar(cached)

            target_raw = merged_raw.get((r, c))
            if target_raw == MERGED_SECONDARY_CELL:
                return ""
            tr, tc = target_raw if target_raw is not None else (r, c)
            raw = ws_raw.cell(tr, tc).value

            if isinstance(raw, str) and raw.strip().startswith("="):
                if row_num_map is None:
                    row_num_map = {}
                    for cc in range(1, ws_raw.max_column + 1):
                        v_cell = _raw_or_cached(tr, cc)
                        n_val = _parse_num(v_cell)
                        if n_val is not None:
                            row_num_map[f"{get_column_letter(cc)}{tr}"] = n_val
                evaluated = _eval_formula(raw, tr, row_num_map)
                return evaluated if evaluated is not None else ""

            return _format_scalar(raw)

        header_row = 1
        best_score = -1
        for r in range(1, min(ws_raw.max_row, 40) + 1):
            vals = [_effective_cell(r, c) for c in range(1, ws_raw.max_column + 1)]
            non_empty = [v for v in vals if v is not None and str(v).strip() != ""]
            text_cells = [v for v in non_empty if _parse_num(v) is None]
            if len(non_empty) >= 2 and len(text_cells) >= max(2, len(non_empty) // 2):
                if len(non_empty) > best_score:
                    best_score = len(non_empty)
                    header_row = r

        active_cols: list[tuple[int, str]] = []
        for c in range(1, ws_raw.max_column + 1):
            hv = _effective_cell(header_row, c)
            hs = str(hv).strip() if hv is not None else ""
            if hs:
                active_cols.append((c, hs))

        norm_headers = [" ".join(hs.lower().split()) for _, hs in active_cols]

        raw_rows: list[tuple[int, list[Any]]] = []
        for r in range(header_row + 1, ws_raw.max_row + 1):
            row_num_map: dict[str, float] = {}
            for cc in range(1, ws_raw.max_column + 1):
                v_cell = _raw_or_cached(r, cc)
                n_val = _parse_num(v_cell)
                if n_val is not None:
                    row_num_map[f"{get_column_letter(cc)}{r}"] = n_val

            row_vals = [_effective_cell(r, c, row_num_map) for c, _ in active_cols]

            for idx, h_norm in enumerate(norm_headers):
                val_here = row_vals[idx]
                if val_here is None or str(val_here).strip() == "":
                    if any(tok in h_norm for tok in ("total ", "extended ", "ext ")):
                        factors = [
                            _parse_num(row_vals[j])
                            for j in range(len(row_vals))
                            if j != idx and _parse_num(row_vals[j]) is not None
                        ]
                        factors = [f for f in factors if f is not None]
                        if len(factors) >= 2:
                            row_vals[idx] = _format_scalar(factors[0] * factors[1])

            raw_rows.append((r, row_vals))

        clean_rows = _filter_bom_rows_structurally(raw_rows, len(active_cols))
        return active_cols, clean_rows
    finally:
        wb_val.close()
        wb_raw.close()


def build_additional_component_record(scan_out: dict[str, Any]) -> dict[str, Any]:
    """Build a display card record from a scan output dict when a component is not in BOM."""
    entries: list[tuple[str, str]] = []
    kv_map: dict[str, str] = {}

    for entry in scan_out.get("entries") or []:
        if isinstance(entry, dict):
            k = str(entry.get("key") or entry.get("label") or "Field").strip()
            v = str(entry.get("value") or "").strip()
            if v:
                entries.append((k, v))
                kv_map[k.lower()] = v

    part_no = ""
    for k_hint, val in entries:
        kl = k_hint.lower()
        if any(tok in kl for tok in ("part", "p/n", "mpn", "mfg", "model", "code")):
            part_no = val
            break
    if not part_no and entries:
        part_no = entries[0][1]

    desc = ""
    for k_hint, val in entries:
        kl = k_hint.lower()
        if any(tok in kl for tok in ("desc", "name", "title")):
            desc = val
            break
    if not desc:
        raw_lines = [str(x).strip() for x in (scan_out.get("raw_lines") or []) if str(x).strip()]
        desc = " | ".join(raw_lines[:3]) if raw_lines else "Not found in BOM"

    supplier = "Unknown"
    for k_hint, val in entries:
        kl = k_hint.lower()
        if any(tok in kl for tok in ("supplier", "vendor", "mfr", "manufacturer")):
            supplier = val
            break

    bom_info = scan_out.get("bom_match") if isinstance(scan_out.get("bom_match"), dict) else {}
    qty = bom_info.get("scanned_qty", 1)

    image_path = (
        scan_out.get("image_path")
        or scan_out.get("processed_image_path")
        or scan_out.get("source_image")
    )

    return {
        "part_no": part_no or "Unlabeled Part",
        "description": desc,
        "qty": qty,
        "supplier": supplier,
        "status": "Needs Review",
        "image_path": str(image_path) if image_path else None,
        "entries": entries,
    }


def load_sheet_preserving_columns(ws, header_row: int = 1):
    headers: list[str] = []
    excel_cols: list[int] = []

    for col_idx in range(1, ws.max_column + 1):
        raw_header = ws.cell(header_row, col_idx).value
        header_text = str(raw_header).strip() if raw_header is not None else ""
        if header_text:
            headers.append(header_text)
            excel_cols.append(col_idx)

    raw_rows: list[tuple[int, list[Any]]] = []
    for row_idx in range(header_row + 1, ws.max_row + 1):
        vals = [ws.cell(row_idx, c).value for c in excel_cols]
        raw_rows.append((row_idx, vals))

    filtered = _filter_bom_rows_structurally(raw_rows, len(headers))

    rows: list[dict[str, Any]] = []
    for row_idx, vals in filtered:
        fmt_vals = ["" if v is None else str(_format_scalar(v)) for v in vals]
        rows.append({
            "excel_row": row_idx,
            "excel_cols": excel_cols,
            "values": fmt_vals,
            "status": "Pending",
            "req": None,
            "rec": 0,
        })

    return headers, excel_cols, rows


def ensure_tracking_columns(ws, header_row: int) -> tuple[int, int]:
    """Ensure 'Received Quantity' and 'Exists on Inventory' sit at the end of header_row."""
    rec_col: int | None = None
    exists_col: int | None = None

    for c in range(1, ws.max_column + 1):
        val = str(ws.cell(header_row, c).value or "").strip().lower()
        if val in {"received quantity", "received qty"}:
            rec_col = c
        elif val in {"exists on inventory", "exists in inventory"}:
            exists_col = c

    if rec_col is None:
        rec_col = max(ws.max_column + 1, 1)
        ws.cell(header_row, rec_col).value = REC_COL_HEADER

    if exists_col is None:
        exists_col = rec_col + 1 if ws.cell(header_row, rec_col).value == REC_COL_HEADER else ws.max_column + 1
        if exists_col == rec_col:
            exists_col += 1
        ws.cell(header_row, exists_col).value = EXISTS_COL_HEADER

    return rec_col, exists_col


def export_updated_bom(source_path: Path, dest_path: Path, sheet_name: str | None = None) -> Path:
    """Save a copy of the working BOM with original data plus the two trailing columns."""
    wb = openpyxl.load_workbook(source_path)
    _ = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(dest_path)
    wb.close()
    return dest_path


def export_shortage_bom(
    source_path: Path,
    dest_path: Path,
    header_row: int,
    base_col_indices: list[int],
    req_col_idx: int | None,
    rec_col_idx: int | None,
    sheet_name: str | None = None,
) -> tuple[Path, int]:
    """
    Create an Excel file with the exact same BOM columns, replacing the two trailing
    columns with 'Shortage Quantity' for items where required > received.
    Returns (saved_path, shortage_item_count).
    """
    active_cols, clean_rows = read_sheet_rows_formula_safe(source_path, sheet_name or "")
    col_header_map = dict(active_cols)

    out_wb = openpyxl.Workbook()
    out_ws = out_wb.active
    out_ws.title = "Shortage Components"

    out_headers = [col_header_map.get(c, "") for c in base_col_indices]
    out_headers.append(SHORTAGE_COL_HEADER)
    out_ws.append(out_headers)

    active_pos_by_excel_col = {c: idx for idx, (c, _) in enumerate(active_cols)}
    req_pos = active_pos_by_excel_col.get(req_col_idx) if req_col_idx is not None else None
    rec_pos = active_pos_by_excel_col.get(rec_col_idx) if rec_col_idx is not None else None

    shortage_count = 0
    for _, row_vals in clean_rows:
        out_row = [
            row_vals[active_pos_by_excel_col[c]] if c in active_pos_by_excel_col else ""
            for c in base_col_indices
        ]
        req_num = _parse_num(row_vals[req_pos]) if req_pos is not None else 0.0
        rec_num = _parse_num(row_vals[rec_pos]) if rec_pos is not None else 0.0
        req_num = req_num or 0.0
        rec_num = rec_num or 0.0

        shortage = req_num - rec_num
        if shortage > 0:
            shortage_count += 1
            shortage_val = int(shortage) if float(shortage).is_integer() else round(shortage, 4)
            out_ws.append(out_row + [shortage_val])

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    out_wb.save(dest_path)
    out_wb.close()
    return dest_path, shortage_count