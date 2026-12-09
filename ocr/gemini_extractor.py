import os
import random
import time
from pathlib import Path
from typing import Any, List, Optional

from google import genai
from google.genai import types
from PIL import Image
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None


def _load_env_file() -> None:
    """Load variables from .env (project root or current directory) into os.environ."""
    if load_dotenv is not None:
        project_root = Path(__file__).resolve().parent.parent
        env_candidate = project_root / ".env"
        if env_candidate.exists():
            load_dotenv(dotenv_path=env_candidate, override=False)
        else:
            load_dotenv(override=False)
        return

    for candidate in (Path(__file__).resolve().parent.parent / ".env", Path.cwd() / ".env"):
        if candidate.exists():
            for raw_line in candidate.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
            break


_load_env_file()


class ExtractedEntry(BaseModel):
    key: str = Field(description="Field or label name as seen or inferred from the image")
    value: str = Field(description="Extracted value for that item")


class GenericExtractionResult(BaseModel):
    raw_lines: List[str] = Field(
        default_factory=list,
        description="All visible text lines in reading order",
    )
    entries: List[ExtractedEntry] = Field(
        default_factory=list,
        description="Dynamic key/value pairs found on the image without using fixed or predefined field names",
    )
    needs_review: bool = Field(
        default=False,
        description="True if handwriting, glare, rotation, or low clarity makes any text uncertain",
    )
    review_reason: Optional[str] = Field(
        default=None,
        description="Brief note if review is needed",
    )


def _get_gemini_keys() -> list[str]:
    """Collect keys from GEMINI_API_KEYS, GEMINI_API_KEY_*, GEMINI_API_KEY, or GOOGLE_API_KEY."""
    keys: list[str] = []

    multi = os.getenv("GEMINI_API_KEYS", "")
    if multi:
        keys.extend(k.strip() for k in multi.split(",") if k.strip())

    for env_name, env_val in sorted(os.environ.items()):
        if env_name.startswith("GEMINI_API_KEY_") and env_val and env_val.strip():
            keys.append(env_val.strip())

    for single in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.getenv(single, "")
        if val and val.strip():
            keys.append(val.strip())

    return list(dict.fromkeys(keys))


class _ExtractorKeyRotator:
    """Chunked round-robin key rotator with instant failover on transient/rate-limit errors."""

    def __init__(self, keys: list[str], chunk_size: int = 2) -> None:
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
        if len(self.keys) > 1 and self._uses_on_current >= self.chunk_size:
            self.index = (self.index + 1) % len(self.keys)
            self._uses_on_current = 0

    def record_request(self) -> None:
        self._uses_on_current += 1

    def rotate_on_error(self) -> bool:
        self._uses_on_current = 0
        if len(self.keys) <= 1:
            return False
        self.index = (self.index + 1) % len(self.keys)
        return True


_EXTRACTOR_ROTATOR: _ExtractorKeyRotator | None = None
_EXTRACTOR_LAST_CALL_TS: float = 0.0


def _get_extractor_rotator(keys: list[str]) -> _ExtractorKeyRotator:
    global _EXTRACTOR_ROTATOR
    chunk_size = int(os.environ.get("GEMINI_KEY_CHUNK_SIZE", "2"))
    if (
        _EXTRACTOR_ROTATOR is None
        or _EXTRACTOR_ROTATOR.keys != keys
        or _EXTRACTOR_ROTATOR.chunk_size != chunk_size
    ):
        _EXTRACTOR_ROTATOR = _ExtractorKeyRotator(keys=keys, chunk_size=chunk_size)
    return _EXTRACTOR_ROTATOR


def extract_with_gemini(image_path: str | Path, model: str = "gemini-3.5-flash-lite") -> dict:
    """
    Open-ended Gemini extraction with no predefined field names or label categories.
    """
    global _EXTRACTOR_LAST_CALL_TS

    _load_env_file()
    keys = _get_gemini_keys()
    if not keys:
        raise RuntimeError(
            "No Gemini API key found. Set GEMINI_API_KEY_1/GEMINI_API_KEY_2, "
            "GEMINI_API_KEYS, or GEMINI_API_KEY in your .env file or environment variables."
        )

    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {path}")

    rotator = _get_extractor_rotator(keys)
    min_interval = float(os.environ.get("GEMINI_MIN_INTERVAL_SEC", "0"))
    max_retries = 6
    keys_tried_in_round = 0
    total_keys = len(rotator.keys)

    prompt = (
        "Extract all visible text from this image accurately. "
        "Handle rotated images, glare, unlabelled layouts, and handwritten text. "
        "Do not force predefined field names or fixed categories; put all visible lines in "
        "reading order into raw_lines, and capture whatever label/value pairs appear into entries."
    )
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=GenericExtractionResult,
        temperature=0.1,
    )

    response = None
    with Image.open(path) as img:
        if min_interval > 0:
            elapsed = time.monotonic() - _EXTRACTOR_LAST_CALL_TS
            if elapsed < min_interval:
                time.sleep(min_interval - elapsed)

        for attempt in range(max_retries + 1):
            try:
                rotator.before_request()
                _EXTRACTOR_LAST_CALL_TS = time.monotonic()
                rotator.record_request()
                client = rotator.get_client()
                response = client.models.generate_content(
                    model=model,
                    contents=[img, prompt],
                    config=config,
                )
                break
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

    if response is None or not response.text:
        raise RuntimeError("Gemini returned an empty response.")

    parsed = GenericExtractionResult.model_validate_json(response.text)
    data = parsed.model_dump()
    raw_lines = data.get("raw_lines") or []
    entries = data.get("entries") or []
    fields_dict = {item["key"]: item["value"] for item in entries if item.get("key")}

    return {
        "engine": "gemini",
        "model": model,
        "raw_lines": raw_lines,
        "entries": entries,
        "needs_review": data.get("needs_review", False),
        "review_reason": data.get("review_reason"),
        "all_text": raw_lines,
        "readable_lines": raw_lines,
        "fields": fields_dict,
        "text_between_barcodes": None,
    }