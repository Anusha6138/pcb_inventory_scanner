import json
import os
import random
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from config import DEFAULT_DB_PATH
from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image as PILImage

try:
    from google import genai
    from google.genai import types
except ImportError:  # pragma: no cover
    genai = None
    types = None

_STOP_ROW_PREFIXES = ("TOTAL", "SUBTOTAL", "GRAND TOTAL", "NOTE", "NOTES", "REMARK", "REMARKS")
_DEFAULT_MATCH_MODEL = os.getenv("GEMINI_BOM_MODEL", "gemini-3.5-flash-lite")

_GREEN_FONT = Font(name="Calibri", size=11, bold=True, color="137333")
_GREEN_FILL = PatternFill(start_color="E6F4EA", end_color="E6F4EA", fill_type="solid")

_ORANGE_FONT = Font(name="Calibri", size=11, bold=True, color="C25900")
_ORANGE_FILL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

_QTY_FONT = Font(name="Calibri", size=11, bold=False, color="1F2937")
_CENTER_ALIGN = Alignment(horizontal="center", vertical="center")
_RIGHT_ALIGN = Alignment(horizontal="right", vertical="center")


def _cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _normalize(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _parse_number(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return None
    match = re.search(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?", s)
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None


def _format_qty(num: float) -> str:
    return str(int(num)) if num.is_integer() else f"{num:g}"


def _extract_candidate_strings(scan_result: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(val: Any) -> None:
        s = _cell_to_str(val)
        if s and s not in seen:
            seen.add(s)
            candidates.append(s)

    for item in scan_result.get("entries") or []:
        if isinstance(item, dict) and item.get("value") is not None:
            _add(item["value"])

    for line in scan_result.get("raw_lines") or []:
        _add(line)

    for line in scan_result.get("all_text") or []:
        _add(line)

    if isinstance(scan_result.get("fields"), dict):
        for v in scan_result["fields"].values():
            _add(v)

    return candidates


def _build_unkeyed_scan_summary(scan_result: dict[str, Any]) -> dict[str, Any]:
    items: list[dict[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for entry in scan_result.get("entries") or []:
        if isinstance(entry, dict):
            raw_key = _cell_to_str(entry.get("key") or entry.get("label"))
            raw_val = _cell_to_str(entry.get("value"))
            if raw_val:
                pair = (raw_key, raw_val)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    items.append({"label_key": raw_key, "value": raw_val})

    raw_lines: list[str] = []
    seen_lines: set[str] = set()
    for line in scan_result.get("raw_lines") or []:
        s = _cell_to_str(line)
        if s and s not in seen_lines:
            seen_lines.add(s)
            raw_lines.append(s)

    return {
        "extracted_items": items,
        "raw_lines": raw_lines[:35],
    }


def _extract_scanned_qty(scan_result: dict[str, Any], default_qty: float = 1.0) -> float:
    """Best-effort extraction of quantity from scan JSON without hardcoding a single key name."""
    qty_key_hints = ("qty", "quantity", "qnty", "pcs", "count", "ea")

    for entry in scan_result.get("entries") or []:
        if isinstance(entry, dict):
            key_s = _cell_to_str(entry.get("key") or entry.get("label")).lower()
            val_s = _cell_to_str(entry.get("value"))
            if any(h in key_s for h in qty_key_hints):
                parsed = _parse_number(val_s)
                if parsed is not None and parsed > 0:
                    return parsed

    for line in scan_result.get("raw_lines") or []:
        line_s = _cell_to_str(line)
        if re.search(r"\b(qty|quantity|qnty)\b", line_s, flags=re.IGNORECASE):
            parsed = _parse_number(line_s)
            if parsed is not None and parsed > 0:
                return parsed

    return default_qty


def _load_gemini_api_keys() -> list[str]:
    """Collect API keys from GEMINI_API_KEYS, GEMINI_API_KEY_*, GEMINI_API_KEY, or GOOGLE_API_KEY."""
    raw_keys: list[str] = []

    multi = os.getenv("GEMINI_API_KEYS", "")
    if multi:
        raw_keys.extend(part.strip() for part in multi.split(",") if part.strip())

    for env_name, env_val in sorted(os.environ.items()):
        if env_name.startswith("GEMINI_API_KEY_") and env_val and env_val.strip():
            raw_keys.append(env_val.strip())

    for single_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.getenv(single_name, "")
        if val and val.strip():
            raw_keys.append(val.strip())

    deduped: list[str] = []
    seen: set[str] = set()
    for k in raw_keys:
        if k not in seen:
            seen.add(k)
            deduped.append(k)
    return deduped


class _GeminiKeyRotator:
    """Handles chunked round-robin rotation (default: 2 requests per key) and immediate error failover."""

    def __init__(self, keys: list[str], chunk_size: int = 2) -> None:
        if not keys:
            raise RuntimeError(
                "No Gemini API keys found. Set GEMINI_API_KEYS, GEMINI_API_KEY_1/2, or GEMINI_API_KEY."
            )
        self.keys = keys
        self.chunk_size = max(1, int(chunk_size))
        self.index = 0
        self._uses_on_current = 0
        self._clients: dict[str, Any] = {}

    @property
    def current_key(self) -> str:
        return self.keys[self.index]

    def get_client(self):
        key = self.current_key
        if key not in self._clients:
            self._clients[key] = genai.Client(api_key=key)
        return self._clients[key]

    def before_request(self) -> None:
        """Advance to the next key once the current key has handled `chunk_size` requests."""
        if len(self.keys) > 1 and self._uses_on_current >= self.chunk_size:
            self.index = (self.index + 1) % len(self.keys)
            self._uses_on_current = 0

    def record_request(self) -> None:
        self._uses_on_current += 1

    def rotate_on_error(self) -> bool:
        """Immediately jump to the next key when a rate-limit or transient error occurs."""
        self._uses_on_current = 0
        if len(self.keys) <= 1:
            return False
        self.index = (self.index + 1) % len(self.keys)
        return True


class InventoryStore:
    """SQLite store for accumulating scanned quantities and logging scan history."""

    def __init__(self, db_path: str | Path = "inventory.db") -> None:
        self.db_path = Path(db_path)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bom_accumulated (
                    bom_file TEXT NOT NULL,
                    sheet_name TEXT NOT NULL,
                    row_idx INTEGER NOT NULL,
                    matched_value TEXT NOT NULL,
                    required_qty REAL,
                    accumulated_qty REAL NOT NULL DEFAULT 0.0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (bom_file, sheet_name, row_idx)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scan_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scanned_at TEXT NOT NULL,
                    bom_file TEXT NOT NULL,
                    sheet_name TEXT NOT NULL,
                    row_idx INTEGER,
                    matched_value TEXT,
                    scanned_qty REAL NOT NULL,
                    accumulated_qty REAL,
                    required_qty REAL,
                    tick_state TEXT NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def get_accumulated(self, bom_file: str, sheet_name: str, row_idx: int) -> float:
        with self._connect() as conn:
            cur = conn.execute(
                """
                SELECT accumulated_qty
                FROM bom_accumulated
                WHERE bom_file = ? AND sheet_name = ? AND row_idx = ?
                """,
                (bom_file, sheet_name, row_idx),
            )
            row = cur.fetchone()
            return float(row["accumulated_qty"]) if row else 0.0

    def add_quantity(
        self,
        bom_file: str,
        sheet_name: str,
        row_idx: int,
        matched_value: str,
        scanned_qty: float,
        required_qty: float | None,
        initial_qty: float = 0.0,
    ) -> tuple[float, float | None]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                SELECT accumulated_qty, required_qty
                FROM bom_accumulated
                WHERE bom_file = ? AND sheet_name = ? AND row_idx = ?
                """,
                (bom_file, sheet_name, row_idx),
            )
            existing = cur.fetchone()
            prev_qty = float(existing["accumulated_qty"]) if existing else float(initial_qty)
            eff_req = (
                required_qty
                if required_qty is not None
                else (
                    float(existing["required_qty"])
                    if existing and existing["required_qty"] is not None
                    else None
                )
            )
            new_qty = prev_qty + float(scanned_qty)

            conn.execute(
                """
                INSERT INTO bom_accumulated (
                    bom_file, sheet_name, row_idx, matched_value, required_qty, accumulated_qty, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(bom_file, sheet_name, row_idx) DO UPDATE SET
                    matched_value = excluded.matched_value,
                    required_qty = COALESCE(excluded.required_qty, bom_accumulated.required_qty),
                    accumulated_qty = excluded.accumulated_qty,
                    updated_at = excluded.updated_at
                """,
                (bom_file, sheet_name, row_idx, matched_value, eff_req, new_qty, now),
            )
            conn.commit()
        return new_qty, eff_req

    def log_scan(
        self,
        bom_file: str,
        sheet_name: str,
        row_idx: int | None,
        matched_value: str | None,
        scanned_qty: float,
        accumulated_qty: float | None,
        required_qty: float | None,
        tick_state: str,
        status: str,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO scan_logs (
                    scanned_at, bom_file, sheet_name, row_idx, matched_value,
                    scanned_qty, accumulated_qty, required_qty, tick_state, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    bom_file,
                    sheet_name,
                    row_idx,
                    matched_value,
                    scanned_qty,
                    accumulated_qty,
                    required_qty,
                    tick_state,
                    status,
                ),
            )
            conn.commit()


class BomMatcher:
    def __init__(
        self,
        excel_path: str | Path,
        sheet_name: str | None = None,
        part_column: str | None = None,
        received_column: str = "Received Quantity",
        mark_column: str = "Exists on Inventory",
        model: str = _DEFAULT_MATCH_MODEL,
        confidence_threshold: float = 0.90,
        db_path: str | Path | None = None,
        key_chunk_size: int | None = None,
    ) -> None:
        self.excel_path = Path(excel_path)
        self.sheet_name = sheet_name
        self.part_column = part_column
        self.received_column = received_column
        self.mark_column = mark_column
        self.model = model
        self.confidence_threshold = confidence_threshold

        resolved_db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        resolved_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.store = InventoryStore(resolved_db_path)

        self._last_call_ts = 0.0
        self._key_chunk_size = (
            key_chunk_size
            if key_chunk_size is not None
            else int(os.getenv("GEMINI_KEY_CHUNK_SIZE", "2"))
        )
        self._rotator: _GeminiKeyRotator | None = None

    def _get_rotator(self) -> _GeminiKeyRotator:
        if genai is None or types is None:
            raise RuntimeError("Gemini SDK unavailable. Ensure 'google-genai' is installed.")
        if self._rotator is None:
            self._rotator = _GeminiKeyRotator(
                keys=_load_gemini_api_keys(),
                chunk_size=self._key_chunk_size,
            )
        return self._rotator

    def _select_worksheet(self, wb):
        if self.sheet_name:
            if self.sheet_name not in wb.sheetnames:
                raise ValueError(
                    f"Sheet '{self.sheet_name}' not found. Available sheets: {wb.sheetnames}"
                )
            return wb[self.sheet_name]
        return wb.active

    def _find_header_row(self, ws) -> int:
        max_r = min(max(ws.max_row, 1), 40)
        max_c = max(ws.max_column, 1)

        best_row: int | None = None
        best_score = -1

        for r_idx in range(1, max_r + 1):
            row_cells = [
                (c_idx, _cell_to_str(ws.cell(row=r_idx, column=c_idx).value))
                for c_idx in range(1, max_c + 1)
            ]
            non_empty = [(c, v) for c, v in row_cells if v]
            if len(non_empty) < 2:
                continue

            label_like = sum(1 for _, v in non_empty if len(v) <= 50)
            if label_like < 2:
                continue

            data_rows_below = 0
            for nr in range(r_idx + 1, min(ws.max_row + 1, r_idx + 12)):
                sub_vals = [
                    _cell_to_str(ws.cell(row=nr, column=c).value)
                    for c in range(1, max_c + 1)
                ]
                sub_non_empty = [v for v in sub_vals if v]
                if not sub_non_empty:
                    continue
                if any(sub_non_empty[0].upper().startswith(p) for p in _STOP_ROW_PREFIXES):
                    continue
                data_rows_below += 1

            if data_rows_below == 0:
                continue

            score = len(non_empty) * 2 + label_like * 2 + data_rows_below * 3
            if score > best_score:
                best_score = score
                best_row = r_idx

        if best_row is None:
            raise ValueError(f"Could not autodetect table header row in sheet '{ws.title}'.")

        return best_row

    def _find_or_create_end_col(self, ws, header_row_idx: int, col_title: str, aliases: set[str] | None = None) -> int:
        """Reuse an existing tracking column (including aliases) or append once at the end."""
        valid_norms = {_normalize(col_title)}
        if aliases:
            valid_norms.update(_normalize(a) for a in aliases)

        last_col = 1
        for c_idx in range(1, ws.max_column + 1):
            val = _cell_to_str(ws.cell(row=header_row_idx, column=c_idx).value)
            if val:
                last_col = c_idx
                if _normalize(val) in valid_norms:
                    return c_idx

        new_col = last_col + 1
        ws.cell(row=header_row_idx, column=new_col, value=col_title)
        return new_col

    def _ensure_end_columns(self, ws, header_row_idx: int) -> tuple[int, int]:
        """Locate the canonical Received Quantity and Exists on Inventory columns."""
        rec_col_idx = self._find_or_create_end_col(
            ws,
            header_row_idx,
            self.received_column,
            aliases={"Received Quantity", "Received Qty"},
        )
        mark_col_idx = self._find_or_create_end_col(
            ws,
            header_row_idx,
            self.mark_column,
            aliases={"Exists on Inventory", "Exists in Inventory"},
        )
        return rec_col_idx, mark_col_idx

    def _detect_required_qty(self, headers: dict[int, str], row_obj: dict[str, Any]) -> float | None:
        """Find BOM required quantity by inspecting column headers for quantity hints."""
        qty_hints = ("qty", "quantity", "req", "required", "bom qty", "order qty")
        for _, col_name in headers.items():
            norm_h = _normalize(col_name)
            low_h = col_name.lower()
            if any(h in low_h or _normalize(h) in norm_h for h in qty_hints):
                if any(
                    skip in low_h
                    for skip in ("variance", "diff", "short", "scanned", "accum", "received", "recvd")
                ):
                    continue
                parsed = _parse_number(row_obj.get(col_name))
                if parsed is not None and parsed > 0:
                    return parsed
        return None

    def _load_sheet(self):
        if not self.excel_path.exists():
            raise FileNotFoundError(f"BOM Excel file not found: {self.excel_path}")

        wb = load_workbook(self.excel_path)
        ws = self._select_worksheet(wb)
        header_row_idx = self._find_header_row(ws)
        rec_col_idx, mark_col_idx = self._ensure_end_columns(ws, header_row_idx)
        reserved_cols = {rec_col_idx, mark_col_idx}

        headers: dict[int, str] = {}
        for c_idx in range(1, ws.max_column + 1):
            if c_idx in reserved_cols:
                continue
            h_val = _cell_to_str(ws.cell(row=header_row_idx, column=c_idx).value)
            if h_val:
                headers[c_idx] = h_val

        rows: list[dict[str, Any]] = []
        for r_idx in range(header_row_idx + 1, ws.max_row + 1):
            non_empty = [
                (c_idx, _cell_to_str(ws.cell(row=r_idx, column=c_idx).value))
                for c_idx in range(1, ws.max_column + 1)
                if c_idx not in reserved_cols
            ]
            non_empty = [(c, v) for c, v in non_empty if v]
            if not non_empty:
                continue

            if any(non_empty[0][1].upper().startswith(p) for p in _STOP_ROW_PREFIXES):
                break

            row_obj: dict[str, Any] = {}
            details: list[str] = []
            primary_label = ""

            for c_idx, val_s in non_empty:
                col_name = headers.get(c_idx, f"Col{c_idx}")
                row_obj[col_name] = val_s
                details.append(f"{col_name}: {val_s}")
                if not primary_label and val_s:
                    primary_label = val_s

            existing_sheet_qty = _parse_number(ws.cell(row=r_idx, column=rec_col_idx).value) or 0.0

            rows.append(
                {
                    "row_idx": r_idx,
                    "data": row_obj,
                    "primary_value": primary_label,
                    "required_qty": self._detect_required_qty(headers, row_obj),
                    "sheet_received_qty": existing_sheet_qty,
                    "summary": " | ".join(details),
                }
            )

        return wb, ws, rec_col_idx, mark_col_idx, rows

    def _call_gemini_with_backoff(
        self, prompt: str, response_schema: dict[str, Any], max_retries: int = 6
    ):
        rotator = self._get_rotator()
        min_interval = float(os.getenv("GEMINI_MIN_INTERVAL_SEC", "0"))
        if min_interval > 0:
            now = time.monotonic()
            elapsed = now - self._last_call_ts
            if elapsed < min_interval:
                time.sleep(min_interval - elapsed)

        keys_tried_in_round = 0
        total_keys = len(rotator.keys)

        for attempt in range(max_retries + 1):
            try:
                rotator.before_request()
                self._last_call_ts = time.monotonic()
                rotator.record_request()
                client = rotator.get_client()
                return client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        response_mime_type="application/json",
                        response_schema=response_schema,
                    ),
                )
            except Exception as exc:
                msg = str(exc).lower()
                is_rate_or_transient = (
                    "429" in msg
                    or "resource_exhausted" in msg
                    or "quota" in msg
                    or "rate" in msg
                    or "503" in msg
                    or "unavailable" in msg
                    or "high demand" in msg
                    or "deadline" in msg
                    or "500" in msg
                    or "internal" in msg
                )
                if not is_rate_or_transient or attempt == max_retries:
                    raise

                rotated = rotator.rotate_on_error()
                keys_tried_in_round += 1

                if rotated and keys_tried_in_round < total_keys:
                    time.sleep(0.1)
                else:
                    keys_tried_in_round = 0
                    sleep_s = min(15.0, (2 ** min(attempt, 3))) + random.uniform(0.2, 0.7)
                    time.sleep(sleep_s)

    def _match_with_gemini(
        self, scan_result: dict[str, Any], bom_rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if not bom_rows:
            return []

        compact_bom = [{"row_idx": r["row_idx"], **r["data"]} for r in bom_rows]
        scan_summary = _build_unkeyed_scan_summary(scan_result)

        prompt = (
            "Match a scanned PCB component label against rows in a Bill of Materials (BOM).\n"
            "IMPORTANT: Label key names vary widely (for example 'PART NO', 'MF part No', 'Mfg P/N', "
            "'Supplier P/N', or unlabelled lines) and rarely match BOM column names verbatim.\n"
            "Ignore label key naming differences and compare the actual VALUES, part numbers, split/combined "
            "codes, descriptions, component categories, packages, and electrical ratings across every extracted "
            "item/line and every BOM column.\n"
            "Rules:\n"
            "- Only return rows that genuinely match the scanned component.\n"
            "- Every returned row_idx MUST exist in the provided BOM Rows.\n"
            "- Set confidence between 0.0 and 1.0 (use >= 0.90 only when clearly and unambiguously matched).\n"
            "- If nothing matches, return an empty matches list.\n\n"
            f"Scanned Label Data:\n{json.dumps(scan_summary, ensure_ascii=False)}\n\n"
            f"BOM Rows:\n{json.dumps(compact_bom, ensure_ascii=False)}"
        )

        response_schema = {
            "type": "OBJECT",
            "properties": {
                "matches": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "row_idx": {"type": "INTEGER"},
                            "matched_value": {"type": "STRING"},
                            "matched_from": {"type": "STRING"},
                            "confidence": {"type": "NUMBER"},
                            "reason": {"type": "STRING"},
                        },
                        "required": ["row_idx", "matched_value", "matched_from", "confidence", "reason"],
                    },
                }
            },
            "required": ["matches"],
        }

        response = self._call_gemini_with_backoff(prompt, response_schema)
        raw_text = (response.text or "").strip()
        if not raw_text:
            return []

        parsed = json.loads(raw_text)
        raw_matches = parsed.get("matches") or []

        row_lookup = {r["row_idx"]: r for r in bom_rows}
        enriched: list[dict[str, Any]] = []
        seen_rows: set[int] = set()

        for m in raw_matches:
            r_idx = m.get("row_idx")
            if r_idx not in row_lookup or r_idx in seen_rows:
                continue
            seen_rows.add(r_idx)
            base = row_lookup[r_idx]
            conf = float(m.get("confidence", 0.0))
            matched_val = _cell_to_str(m.get("matched_value")) or base["primary_value"]
            enriched.append(
                {
                    **base,
                    "matched_value": matched_val,
                    "matched_from": _cell_to_str(m.get("matched_from")),
                    "score": conf,
                    "reason": _cell_to_str(m.get("reason")),
                }
            )

        enriched.sort(key=lambda x: x["score"], reverse=True)
        return enriched

    def _write_received_qty_and_tick(
        self,
        rec_cell,
        tick_cell,
        accumulated_qty: float,
        is_complete: bool,
    ) -> None:
        rec_val: int | float = (
            int(accumulated_qty) if float(accumulated_qty).is_integer() else accumulated_qty
        )
        rec_cell.value = rec_val
        rec_cell.font = _QTY_FONT
        rec_cell.alignment = _RIGHT_ALIGN

        tick_cell.value = "Yes" if accumulated_qty > 0 else "No"
        tick_cell.alignment = _CENTER_ALIGN
        if accumulated_qty <= 0:
            tick_cell.font = _ORANGE_FONT
            tick_cell.fill = _ORANGE_FILL
        elif is_complete:
            tick_cell.font = _GREEN_FONT
            tick_cell.fill = _GREEN_FILL
        else:
            tick_cell.font = _ORANGE_FONT
            tick_cell.fill = _ORANGE_FILL

    def match_and_mark(
            self,
            scan_result: dict[str, Any],
            interactive: bool = True,
            image_path: str | Path | None = None,
        ) -> dict[str, Any]:
            wb, ws, rec_col_idx, mark_col_idx, bom_rows = self._load_sheet()
            candidates = _extract_candidate_strings(scan_result)
            scanned_qty = _extract_scanned_qty(scan_result, default_qty=1.0)

            matches = self._match_with_gemini(scan_result, bom_rows)
            high_conf_threshold = max(self.confidence_threshold, 0.90)

            chosen: dict[str, Any] | None = None
            status = "not_found"

            if not matches:
                status = "not_found"
            elif len(matches) == 1 and matches[0]["score"] >= high_conf_threshold:
                chosen = matches[0]
                status = "matched_auto"
            else:
                status = "manual_confirmation_required"
                chosen = self._confirm_manually(matches[:5], candidates, interactive=interactive)
                if chosen is not None:
                    status = "matched_confirmed"
                else:
                    status = "skipped_by_user" if interactive else "skipped_non_interactive"

            accumulated_qty: float | None = None
            required_qty: float | None = None
            shortage_qty: float | None = None
            tick_state = "none"
            not_in_bom_logged = False

            if chosen is not None:
                resolved_bom_path = str(self.excel_path.resolve())
                initial_qty = chosen.get("sheet_received_qty", 0.0)
                accumulated_qty, required_qty = self.store.add_quantity(
                    bom_file=resolved_bom_path,
                    sheet_name=ws.title,
                    row_idx=chosen["row_idx"],
                    matched_value=chosen["matched_value"],
                    scanned_qty=scanned_qty,
                    required_qty=chosen.get("required_qty"),
                    initial_qty=initial_qty,
                )

                if required_qty is not None:
                    is_complete = accumulated_qty >= required_qty
                    shortage_qty = max(0.0, required_qty - accumulated_qty)
                else:
                    is_complete = True
                    shortage_qty = 0.0

                tick_state = "green_complete" if is_complete else "orange_partial"
                self._write_received_qty_and_tick(
                    rec_cell=ws.cell(row=chosen["row_idx"], column=rec_col_idx),
                    tick_cell=ws.cell(row=chosen["row_idx"], column=mark_col_idx),
                    accumulated_qty=accumulated_qty,
                    is_complete=is_complete,
                )
                wb.save(self.excel_path)

                if is_complete:
                    print(
                        f"[BOM Qty] Row {chosen['row_idx']}: Received={_format_qty(accumulated_qty)}"
                        + (f" / Req={_format_qty(required_qty)}" if required_qty is not None else "")
                        + " -> COMPLETE (Green ✓)"
                    )
                else:
                    print(
                        f"[BOM Qty] Row {chosen['row_idx']}: Received={_format_qty(accumulated_qty)} / "
                        f"Req={_format_qty(required_qty)} (Shortage: {_format_qty(shortage_qty)}) -> PARTIAL (Orange ✓)"
                    )
            else:
                self.append_not_in_bom_detail(
                    wb=wb,
                    bom_ws=ws,
                    scan_result=scan_result,
                    image_path=image_path,
                    reason=status,
                    scanned_qty=scanned_qty,
                )
                wb.save(self.excel_path)
                not_in_bom_logged = True

            self.store.log_scan(
                bom_file=str(self.excel_path.resolve()),
                sheet_name=ws.title,
                row_idx=chosen["row_idx"] if chosen else None,
                matched_value=chosen["matched_value"] if chosen else None,
                scanned_qty=scanned_qty,
                accumulated_qty=accumulated_qty,
                required_qty=required_qty,
                tick_state=tick_state,
                status=status,
            )

            matched_val = chosen["matched_value"] if chosen else None

            return {
                "status": status,
                "excel_path": str(self.excel_path),
                "sheet": ws.title,
                "matched_row": chosen["row_idx"] if chosen else None,
                "matched_value": matched_val,
                "matched_part_number": matched_val,
                "matched_from": chosen["matched_from"] if chosen else None,
                "score": chosen["score"] if chosen else None,
                "scanned_qty": scanned_qty,
                "received_qty": accumulated_qty,
                "accumulated_qty": accumulated_qty,
                "required_qty": required_qty,
                "shortage_qty": shortage_qty,
                "tick_state": tick_state,
                "tick_written": chosen is not None,
                "not_in_bom_logged": not_in_bom_logged,
            }

    def _confirm_manually(
        self,
        options: list[dict[str, Any]],
        candidates: list[str],
        interactive: bool,
    ) -> dict[str, Any] | None:
        print("\n[BOM CONFIRMATION REQUIRED] Multiple or uncertain BOM matches found.")
        if candidates:
            print("Extracted items:", ", ".join(candidates[:8]))
        for idx, opt in enumerate(options, start=1):
            reason_part = f" — {opt['reason']}" if opt.get("reason") else ""
            print(
                f"  {idx}. Row {opt['row_idx']}: {opt['matched_value']} "
                f"(from '{opt['matched_from']}', conf={opt['score']:.2f}) -> {opt['summary']}{reason_part}"
            )
        print("  0. None / Skip marking")

        if not interactive:
            print("Non-interactive mode: skipping automatic tick.")
            return None

        while True:
            choice = input("Select row number to mark '✓' (or 0 to skip): ").strip()
            if choice == "0" or choice.lower() in {"n", "no", "skip"}:
                return None
            if choice.isdigit():
                idx = int(choice)
                if 1 <= idx <= len(options):
                    return options[idx - 1]
            print("Invalid selection. Enter a listed number or 0.")

    def append_not_in_bom_detail(
            self,
            wb,
            bom_ws,
            scan_result: dict[str, Any],
            image_path: str | Path | None = None,
            reason: str = "not_found",
            scanned_qty: float = 1.0,
            cards_per_row: int = 3,
            max_detail_lines: int = 6,
        ) -> None:
            """
            Place each unlisted component in the 'Not in BOM' sheet (right next to the BOM sheet)
            as a compact card: captured image on top, reason it's in 'Not in BOM' plus raw extracted
            key/value items or lines below, and subsequent unlisted components side-by-side.
            """
            tab_name = "Not in BOM"
            if tab_name in wb.sheetnames:
                ws = wb[tab_name]
            else:
                bom_idx = wb.sheetnames.index(bom_ws.title)
                ws = wb.create_sheet(title=tab_name, index=bom_idx + 1)

            cards_per_row = max(1, int(cards_per_row))
            card_span_cols = 2  # Each card uses 2 columns: [Key / Label | Value]

            for c_idx in range(1, cards_per_row * card_span_cols + 1):
                col_letter = get_column_letter(c_idx)
                if not ws.column_dimensions[col_letter].width:
                    ws.column_dimensions[col_letter].width = 18 if c_idx % 2 == 1 else 28

            # Only record why it landed in 'Not in BOM' + whatever was extracted from the scan
            details: list[tuple[str, str]] = [("Not in BOM Reason", reason)]

            seen: set[tuple[str, str]] = set()
            for entry in scan_result.get("entries") or []:
                if isinstance(entry, dict):
                    k = _cell_to_str(entry.get("key") or entry.get("label")) or "Extracted"
                    v = _cell_to_str(entry.get("value"))
                    if v and (k.lower(), v.lower()) not in seen:
                        seen.add((k.lower(), v.lower()))
                        details.append((k, v))

            if len(details) == 1:
                for line in (scan_result.get("raw_lines") or [])[:max_detail_lines]:
                    v = _cell_to_str(line)
                    if v and ("line", v.lower()) not in seen:
                        seen.add(("line", v.lower()))
                        details.append(("Line", v))

            details = details[: max_detail_lines + 1]

            existing_cards = (
                int(ws.cell(row=1, column=1).comment.text.split(":", 1)[1])
                if (
                    ws.cell(row=1, column=1).comment
                    and ws.cell(row=1, column=1).comment.text.startswith("CARD_COUNT:")
                )
                else 0
            )

            card_idx = existing_cards
            band_idx = card_idx // cards_per_row
            slot_in_band = card_idx % cards_per_row

            img_rows = 6
            img_row_h = 20
            detail_row_h = 19
            rows_per_band = img_rows + len(details) + 2

            top_row = 1 + band_idx * rows_per_band
            start_col = 1 + slot_in_band * card_span_cols
            end_col = start_col + card_span_cols - 1

            thin = Side(style="thin", color="D1D5DB")
            border = Border(left=thin, right=thin, top=thin, bottom=thin)
            reason_font = Font(name="Calibri", size=9, bold=True, color="991B1B")
            reason_fill = PatternFill(start_color="FEF2F2", end_color="FEF2F2", fill_type="solid")
            key_font = Font(name="Calibri", size=9, bold=True, color="374151")
            key_fill = PatternFill(start_color="F3F4F6", end_color="F3F4F6", fill_type="solid")
            val_font = Font(name="Calibri", size=9, bold=False, color="111827")

            for r in range(top_row, top_row + img_rows):
                cur_h = ws.row_dimensions[r].height or 0
                ws.row_dimensions[r].height = max(cur_h, img_row_h)

            for idx in range(len(details)):
                r = top_row + img_rows + idx
                cur_h = ws.row_dimensions[r].height or 0
                ws.row_dimensions[r].height = max(cur_h, detail_row_h)

            ws.merge_cells(
                start_row=top_row,
                start_column=start_col,
                end_row=top_row + img_rows - 1,
                end_column=end_col,
            )
            for r in range(top_row, top_row + img_rows):
                for c in range(start_col, end_col + 1):
                    ws.cell(row=r, column=c).border = border

            img_path_obj = Path(image_path) if image_path else None
            if img_path_obj and img_path_obj.exists():
                start_col_letter = get_column_letter(start_col)
                end_col_letter = get_column_letter(end_col)
                box_w_px = (
                    int(
                        (
                            (ws.column_dimensions[start_col_letter].width or 28)
                            + (ws.column_dimensions[end_col_letter].width or 28)
                        )
                        * 7.5
                    )
                    - 12
                )
                box_h_px = int(img_rows * img_row_h * 1.33) - 8

                with PILImage.open(img_path_obj) as pil_img:
                    scale = min(
                        box_w_px / max(pil_img.width, 1),
                        box_h_px / max(pil_img.height, 1),
                        1.0,
                    )
                    target_w = max(40, int(pil_img.width * scale))
                    target_h = max(40, int(pil_img.height * scale))

                xl_img = XLImage(str(img_path_obj))
                xl_img.width = target_w
                xl_img.height = target_h
                anchor_cell = f"{ws.cell(row=top_row, column=start_col).coordinate}"
                ws.add_image(xl_img, anchor_cell)

            for offset, (k_text, v_text) in enumerate(details):
                r = top_row + img_rows + offset
                is_reason_row = offset == 0
                k_cell = ws.cell(row=r, column=start_col, value=k_text)
                k_cell.font = reason_font if is_reason_row else key_font
                k_cell.fill = reason_fill if is_reason_row else key_fill
                k_cell.border = border
                k_cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

                v_cell = ws.cell(row=r, column=end_col, value=v_text)
                v_cell.font = reason_font if is_reason_row else val_font
                v_cell.fill = reason_fill if is_reason_row else PatternFill(fill_type=None)
                v_cell.border = border
                v_cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

            ws.cell(row=1, column=1).comment = Comment(f"CARD_COUNT:{card_idx + 1}", "pcb_scanner")