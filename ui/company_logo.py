from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QLabel, QWidget


def get_company_logo_path(filename: str = "company_logo.png") -> Path:
    """Resolve the logo file inside the project's `assets/` directory."""
    return Path(__file__).resolve().parent.parent / "assets" / filename


def load_company_pixmap(filename: str = "company_logo.png") -> QPixmap | None:
    """Load the company logo pixmap, or return None if missing/invalid."""
    logo_path = get_company_logo_path(filename)
    if not logo_path.exists() or not logo_path.is_file():
        return None
    pixmap = QPixmap(str(logo_path))
    return None if pixmap.isNull() else pixmap


def apply_company_logo(
    window: QWidget,
    logo_label: QLabel | None = None,
    *,
    size: int = 32,
    filename: str = "company_logo.png",
) -> bool:
    """Set window icon and optional sidebar QLabel logo; returns True if applied."""
    pixmap = load_company_pixmap(filename)
    if pixmap is None:
        return False

    window.setWindowIcon(QIcon(pixmap))

    if logo_label is not None:
        scaled = pixmap.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        logo_label.setPixmap(scaled)
        logo_label.setText("")

    return True
