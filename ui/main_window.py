from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
from ui.company_logo import apply_company_logo

from ui.additional_components_view import AdditionalComponentsPanel
from ui.bom_sheet_io import build_additional_component_record, read_sheet_rows_formula_safe, ensure_tracking_columns, export_updated_bom, export_shortage_bom, _filter_bom_rows_structurally
from ui.manual_approval_dialog import ManualApprovalBridge
from openpyxl.styles import Alignment, Font, PatternFill
import openpyxl
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QSpinBox,
)

from ui.scanned_rows_strip import ScannedRowsStrip

from config import (
    APP_DATA_DIR,
    BOMS_DIR,
    DEFAULT_DB_PATH,
    IMAGES_ORIGINAL_DIR,
    IMAGES_PROCESSED_DIR,
    OUTPUT_DIR,
)
from image_cleanup import cleanup_images_older_than
from ui.worker import ScanQueueWorker, import_bom_to_appdata

APP_VERSION = "v1.0.0"

STYLESHEET = """
QMainWindow, QWidget#AppRoot {
    background-color: #f4f6f9;
    color: #0f172a;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

QFrame#TopNavBar {
    background-color: #0b1f3a;
    border-bottom: 1px solid #16325b;
}

QFrame#Sidebar {
    background-color: #0b1f3a;
    border-right: 1px solid #16325b;
}

QPushButton#NavBtn {
    background-color: transparent;
    color: #cbd5e1;
    text-align: left;
    padding: 11px 14px;
    border-radius: 8px;
    font-weight: 600;
    border: none;
}

QPushButton#NavBtn:hover {
    background-color: #16325b;
    color: #ffffff;
}

QPushButton#NavBtn[active="true"] {
    background-color: #1d4ed8;
    color: #ffffff;
}

QPushButton#NavBtn:disabled {
    color: #64748b;
    background-color: transparent;
}

QFrame.card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
}

QFrame#ServiceCardAvailable {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 12px;
}

QFrame#ServiceCardAvailable:hover {
    border: 1.5px solid #1d4ed8;
    background-color: #f8faff;
}

QFrame#ServiceCardDisabled {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}

QFrame#UploadBanner {
    background-color: #ffffff;
    border: 1.5px dashed #93c5fd;
    border-radius: 10px;
}

QFrame#UploadBanner[dragOver="true"] {
    background-color: #eff6ff;
    border: 2px solid #1d4ed8;
}

QLabel.page-title {
    font-size: 22px;
    font-weight: 700;
    color: #0b1f3a;
}

QLabel.subtitle {
    font-size: 13px;
    color: #475569;
}

QLabel.card-label {
    font-size: 12px;
    color: #64748b;
    font-weight: 600;
}

QLabel.card-value {
    font-size: 24px;
    font-weight: 700;
    color: #0b1f3a;
}

QPushButton.primary-btn {
    background-color: #1d4ed8;
    color: #ffffff;
    border: none;
    border-radius: 7px;
    padding: 8px 16px;
    font-weight: 600;
}

QPushButton.primary-btn:hover {
    background-color: #1e40af;
}

QPushButton.primary-btn:disabled {
    background-color: #94a3b8;
}

QPushButton.success-btn {
    background-color: #16a34a;
    color: #ffffff;
    border: none;
    border-radius: 7px;
    padding: 9px 18px;
    font-weight: 700;
}

QPushButton.success-btn:hover {
    background-color: #15803d;
}

QPushButton.success-btn:disabled {
    background-color: #94a3b8;
}

QPushButton.secondary-btn {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 8px 14px;
    font-weight: 600;
}

QPushButton.secondary-btn:hover {
    background-color: #f1f5f9;
}

QPushButton.page-btn {
    background-color: #ffffff;
    color: #334155;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 5px 10px;
    font-weight: 600;
    min-width: 34px;
}

QPushButton.page-btn:hover {
    background-color: #eff6ff;
    border-color: #93c5fd;
}

QPushButton.page-btn[current="true"] {
    background-color: #1d4ed8;
    color: #ffffff;
    border-color: #1d4ed8;
}

QPushButton.page-btn:disabled {
    color: #94a3b8;
    background-color: #f8fafc;
}

QLineEdit, QComboBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 6px 10px;
    color: #0f172a;
}

QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #1d4ed8;
}

QTableWidget {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    gridline-color: #e2e8f0;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
}

QHeaderView::section {
    background-color: #f1f5f9;
    color: #0f172a;
    font-weight: 700;
    padding: 9px 10px;
    border: none;
    border-right: 1px solid #e2e8f0;
    border-bottom: 1px solid #cbd5e1;
}
"""


def _detect_header_row(ws) -> int:
    keywords = (
        "part",
        "pn",
        "mpn",
        "mfr",
        "item",
        "qty",
        "req",
        "rec",
        "rem",
        "desc",
        "description",
        "manufacturer",
        "match",
        "tick",
        "status",
    )
    best_row = 1
    best_score = -1
    max_scan = min(ws.max_row, 15)
    for r in range(1, max_scan + 1):
        vals = [str(ws.cell(r, c).value or "").strip() for c in range(1, ws.max_column + 1)]
        non_empty = [v for v in vals if v]
        if len(non_empty) < 2:
            continue
        score = sum(1 for v in non_empty if any(k in v.lower() for k in keywords))
        if score > best_score:
            best_score = score
            best_row = r
    return best_row


def _format_cell_value(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()

def _read_sheet_rows(bom_path: Path, sheet_name: str, data_only: bool):
    wb = openpyxl.load_workbook(bom_path, data_only=data_only)
    ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active
    header_row = _detect_header_row(ws)
    raw_cols = [
        (c, str(ws.cell(header_row, c).value or "").strip())
        for c in range(1, ws.max_column + 1)
    ]
    active_cols = [(c, h if h else f"Column {c}") for c, h in raw_cols if h]
    if not active_cols:
        active_cols = [(c, f"Column {c}") for c in range(1, ws.max_column + 1)]

    extracted = []
    for r in range(header_row + 1, ws.max_row + 1):
        raw_vals = [ws.cell(r, c).value for c, _ in active_cols]
        extracted.append((r, raw_vals))

    wb.close()
    return active_cols, extracted

def _parse_number(text: Any) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = str(text).replace(",", "").strip()
    if not cleaned or cleaned == "—":
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


class ClickableCard(QFrame):
    def __init__(self, enabled: bool = True, on_click=None, parent=None) -> None:
        super().__init__(parent)
        self._enabled = enabled
        self._on_click = on_click
        self.setObjectName("ServiceCardAvailable" if enabled else "ServiceCardDisabled")
        if enabled:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event) -> None:
        if self._enabled and event.button() == Qt.MouseButton.LeftButton and callable(self._on_click):
            self._on_click()
        super().mousePressEvent(event)


class BomDropZone(QFrame):
    def __init__(self, on_file_dropped, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("UploadBanner")
        self.setAcceptDrops(True)
        self._on_file_dropped = on_file_dropped

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                p = Path(url.toLocalFile())
                if p.suffix.lower() in (".xlsx", ".xls"):
                    self.setProperty("dragOver", "true")
                    self.style().unpolish(self)
                    self.style().polish(self)
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragOver", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragOver", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        for url in event.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.suffix.lower() in (".xlsx", ".xls") and p.is_file():
                self._on_file_dropped(p)
                event.acceptProposedAction()
                return
        event.ignore()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PCB Inventory Scanner")
        self.setStyleSheet(STYLESHEET)

        self.active_bom_path: Path | None = None
        self.bom_headers: list[str] = []
        self.bom_rows: list[dict[str, Any]] = []
        self.filtered_rows: list[dict[str, Any]] = []
        self.current_page: int = 1
        self.rows_per_page: int = 30
    
        self.bom_header_row: int = 1
        self.bom_base_col_indices: list[int] = []
        self.req_col_idx: int | None = None
        self.rec_col_idx: int | None = None
        self.rem_col_idx: int | None = None
        self.tick_col_idx: int | None = None
        self.part_col_idx: int | None = None

        self.worker: ScanQueueWorker | None = None
        self.approval_bridge = ManualApprovalBridge(self)
        self.progress_dialog: QProgressDialog | None = None
        self._bom_toast_frame: QFrame | None = None

        self._build_ui()
        apply_company_logo(self, logo_label=getattr(self, "brand_logo_lbl", None), size=32)
        self._load_existing_bom_if_present()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("AppRoot")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.stack = QStackedWidget()
        self.home_page = self._build_home_screen()
        self.scanner_page = self._build_scanner_workspace()
        self.settings_page = self._build_settings_screen()
        self.about_page = self._build_about_screen()

        self.stack.addWidget(self.home_page)      # index 0
        self.stack.addWidget(self.scanner_page)   # index 1
        self.stack.addWidget(self.settings_page)  # index 2
        self.stack.addWidget(self.about_page)     # index 3

        outer.addWidget(self.stack)
        self.stack.setCurrentIndex(0)

    def _make_chip_logo(self, size: int = 32, bg: str = "#1d4ed8", fg: str = "#ffffff") -> QLabel:
        logo = QLabel("IC")
        logo.setFixedSize(size, size)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 7px; "
            f"font-weight: 800; font-size: {max(11, size // 2 - 2)}px;"
        )
        return logo

    # ------------------------------------------------------------------
    # Screen 1: Home / Service Selection
    # ------------------------------------------------------------------
    def _build_home_screen(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top Navigation Bar
        top_bar = QFrame()
        top_bar.setObjectName("TopNavBar")
        top_bar.setFixedHeight(58)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(24, 0, 24, 0)
        top_layout.setSpacing(12)

        top_layout.addWidget(self._make_chip_logo(30, "#2563eb", "#ffffff"))
        brand_lbl = QLabel("PCB Inventory Scanner")
        brand_lbl.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: 700;")
        top_layout.addWidget(brand_lbl)
        top_layout.addStretch()

        nav_home_btn = QPushButton("Services")
        nav_home_btn.setStyleSheet(
            "background-color: #16325b; color: #ffffff; padding: 6px 14px; "
            "border-radius: 6px; font-weight: 600;"
        )
        nav_settings_btn = QPushButton("Settings")
        nav_settings_btn.setStyleSheet(
            "background-color: transparent; color: #cbd5e1; padding: 6px 14px; "
            "border-radius: 6px; font-weight: 600;"
        )
        nav_settings_btn.clicked.connect(lambda: self.stack.setCurrentIndex(2))

        nav_about_btn = QPushButton("About")
        nav_about_btn.setStyleSheet(
            "background-color: transparent; color: #cbd5e1; padding: 6px 14px; "
            "border-radius: 6px; font-weight: 600;"
        )
        nav_about_btn.clicked.connect(lambda: self.stack.setCurrentIndex(3))

        top_layout.addWidget(nav_home_btn)
        top_layout.addWidget(nav_settings_btn)
        top_layout.addWidget(nav_about_btn)
        layout.addWidget(top_bar)

        # Center Content Area
        center_wrap = QVBoxLayout()
        center_wrap.setContentsMargins(40, 36, 40, 24)
        center_wrap.setSpacing(24)

        heading_box = QVBoxLayout()
        heading_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading_box.setSpacing(6)

        heading = QLabel("Choose a Service")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-size: 28px; font-weight: 700; color: #0b1f3a;")

        subtitle = QLabel("Select the service you want to access.")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setProperty("class", "subtitle")

        heading_box.addWidget(heading)
        heading_box.addWidget(subtitle)
        center_wrap.addLayout(heading_box)

        # Modular Service Cards Row (easy to append more cards later)
        self.service_cards_layout = QHBoxLayout()
        self.service_cards_layout.setSpacing(24)
        self.service_cards_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        scanner_card = self._create_service_card(
            badge_icon="▣",
            badge_bg="#dbeafe",
            badge_fg="#1d4ed8",
            title="Inventory Scanner",
            description="Upload BOM files, scan component packets, and track inventory quantities.",
            status_text="Available",
            status_bg="#dcfce7",
            status_fg="#15803d",
            available=True,
            button_text="Open Service →",
            on_open=self._open_inventory_scanner,
        )
        scanner_card.setFixedWidth(420)
        scanner_card.setMinimumHeight(250)

        inspection_card = self._create_service_card(
            badge_icon="✓",
            badge_bg="#e2e8f0",
            badge_fg="#64748b",
            title="PCB Inspection",
            description="Inspect and verify PCB boards.",
            status_text="Coming Soon",
            status_bg="#f1f5f9",
            status_fg="#64748b",
            available=False,
            button_text="Coming Soon",
            on_open=None,
        )
        inspection_card.setFixedWidth(420)
        inspection_card.setMinimumHeight(250)

        self.service_cards_layout.addWidget(scanner_card)
        self.service_cards_layout.addWidget(inspection_card)
        center_wrap.addLayout(self.service_cards_layout)
        center_wrap.addStretch()

        layout.addLayout(center_wrap, stretch=1)

        # Bottom Version Footer
        footer = QFrame()
        footer.setStyleSheet("background-color: #ffffff; border-top: 1px solid #e2e8f0;")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(24, 10, 24, 10)
        ver_lbl = QLabel(f"PCB Inventory Scanner • {APP_VERSION}")
        ver_lbl.setProperty("class", "card-label")
        storage_lbl = QLabel(f"Data Store: {APP_DATA_DIR}")
        storage_lbl.setProperty("class", "card-label")
        footer_layout.addWidget(ver_lbl)
        footer_layout.addStretch()
        footer_layout.addWidget(storage_lbl)
        layout.addWidget(footer)

        return page

    def _create_service_card(
        self,
        badge_icon: str,
        badge_bg: str,
        badge_fg: str,
        title: str,
        description: str,
        status_text: str,
        status_bg: str,
        status_fg: str,
        available: bool,
        button_text: str,
        on_open,
    ) -> ClickableCard:
        card = ClickableCard(enabled=available, on_click=on_open)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 20, 22, 20)
        card_layout.setSpacing(12)

        top_row = QHBoxLayout()
        icon_box = QLabel(badge_icon)
        icon_box.setFixedSize(44, 44)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_box.setStyleSheet(
            f"background-color: {badge_bg}; color: {badge_fg}; "
            "border-radius: 10px; font-size: 20px; font-weight: 700;"
        )

        status_pill = QLabel(status_text)
        status_pill.setStyleSheet(
            f"background-color: {status_bg}; color: {status_fg}; "
            "padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700;"
        )

        top_row.addWidget(icon_box)
        top_row.addStretch()
        top_row.addWidget(status_pill)
        card_layout.addLayout(top_row)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(
            f"font-size: 18px; font-weight: 700; color: {'#0b1f3a' if available else '#64748b'};"
        )
        desc_lbl = QLabel(description)
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(
            f"font-size: 13px; color: {'#475569' if available else '#94a3b8'};"
        )

        card_layout.addWidget(title_lbl)
        card_layout.addWidget(desc_lbl)
        card_layout.addStretch()

        btn = QPushButton(button_text)
        btn.setEnabled(available)
        if available:
            btn.setProperty("class", "primary-btn")
            btn.clicked.connect(on_open)
        else:
            btn.setStyleSheet(
                "background-color: #e2e8f0; color: #64748b; border: none; "
                "border-radius: 7px; padding: 8px 14px; font-weight: 600;"
            )
        card_layout.addWidget(btn)
        return card

    def _open_inventory_scanner(self) -> None:
        self.stack.setCurrentIndex(1)
        self._set_sidebar_active("scanner")

    def _on_row_selected(self) -> None:
        selected = self.bom_table.currentRow()
        if selected < 0:
            return
        first_item = self.bom_table.item(selected, 0)
        if not first_item:
            return
        row_data: dict[str, Any] | None = first_item.data(Qt.ItemDataRole.UserRole)
        if row_data:
            self.manual_qty_spin.setValue(int(row_data["rec"]))

    # ------------------------------------------------------------------
    # Screen 2: Inventory Scanner Workspace (Sidebar + Main Content)
    # ------------------------------------------------------------------
    def _build_scanner_workspace(self) -> QWidget:
        wrapper = QWidget()
        h_layout = QHBoxLayout(wrapper)
        h_layout.setContentsMargins(0, 0, 0, 0)
        h_layout.setSpacing(0)

        # Dark Navy Left Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 16)
        sb_layout.setSpacing(8)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(10)
        logo_row.addWidget(self._make_chip_logo(34, "#2563eb", "#ffffff"))
        sb_brand = QLabel("PCB Inventory\nScanner")
        sb_brand.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: 700;")
        logo_row.addWidget(sb_brand)
        sb_layout.addLayout(logo_row)
        sb_layout.addSpacing(12)

        self.nav_buttons: dict[str, QPushButton] = {}

        def _add_nav(key: str, label: str, enabled: bool = True, callback=None) -> None:
            btn = QPushButton(label)
            btn.setObjectName("NavBtn")
            btn.setEnabled(enabled)
            btn.setProperty("active", "true" if key == "scanner" else "false")
            if callback:
                btn.clicked.connect(callback)
            self.nav_buttons[key] = btn
            sb_layout.addWidget(btn)

        _add_nav("home", "⌂   Home", True, lambda: self.stack.setCurrentIndex(0))
        _add_nav("scanner", "▣   Inventory Scanner", True, self._open_inventory_scanner)
        _add_nav("inspection", "✓   PCB Inspection (Soon)", False, None)
        _add_nav("settings", "⚙   Settings", True, lambda: self.stack.setCurrentIndex(2))
        _add_nav("about", "ⓘ   About", True, lambda: self.stack.setCurrentIndex(3))

        sb_layout.addStretch()
        sb_ver = QLabel(APP_VERSION)
        sb_ver.setStyleSheet("color: #64748b; font-size: 11px; padding-left: 6px;")
        sb_layout.addWidget(sb_ver)

        h_layout.addWidget(sidebar)

        # Right Main Workspace
        content = QWidget()
        c_layout = QVBoxLayout(content)
        c_layout.setContentsMargins(22, 16, 22, 16)
        c_layout.setSpacing(12)

        # 1. Back to Home Navigation
        nav_top = QHBoxLayout()
        back_btn = QPushButton("←  Back to Home")
        back_btn.setProperty("class", "secondary-btn")
        back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        nav_top.addWidget(back_btn)
        nav_top.addStretch()

        self.sheet_combo = QComboBox()
        self.sheet_combo.setMinimumWidth(160)
        self.sheet_combo.setToolTip("Select BOM worksheet")
        self.sheet_combo.currentTextChanged.connect(self._refresh_bom_table)
        nav_top.addWidget(QLabel("Sheet:"))
        nav_top.addWidget(self.sheet_combo)
        c_layout.addLayout(nav_top)

        # 2. Page Heading & Subtitle
        title_row = QHBoxLayout()
        title_icon = QLabel("▣")
        title_icon.setFixedSize(34, 34)
        title_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_icon.setStyleSheet(
            "background-color: #dbeafe; color: #1d4ed8; border-radius: 8px; "
            "font-size: 16px; font-weight: 700;"
        )
        t_text = QVBoxLayout()
        t_text.setSpacing(2)
        p_title = QLabel("Inventory Scanner")
        p_title.setProperty("class", "page-title")
        p_sub = QLabel("Upload your BOM Excel file to view and track component inventory.")
        p_sub.setProperty("class", "subtitle")
        t_text.addWidget(p_title)
        t_text.addWidget(p_sub)

        title_row.addWidget(title_icon)
        title_row.addLayout(t_text)
        title_row.addStretch()
        c_layout.addLayout(title_row)

        # 3. BOM Excel Upload Section (supports drag-and-drop & file picker)
        self.upload_zone = BomDropZone(self._handle_bom_file_selected)
        up_layout = QHBoxLayout(self.upload_zone)
        up_layout.setContentsMargins(16, 10, 16, 10)
        up_layout.setSpacing(14)

        up_icon = QLabel("↑")
        up_icon.setFixedSize(38, 38)
        up_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        up_icon.setStyleSheet(
            "background-color: #eff6ff; color: #1d4ed8; border-radius: 8px; "
            "font-size: 18px; font-weight: 700;"
        )

        up_info = QVBoxLayout()
        up_info.setSpacing(2)
        self.upload_heading_lbl = QLabel("Upload BOM Excel File")
        self.upload_heading_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #0b1f3a;")
        self.upload_meta_lbl = QLabel("Supported formats: .xlsx, .xls  •  Drag & drop or choose file")
        self.upload_meta_lbl.setProperty("class", "card-label")
        up_info.addWidget(self.upload_heading_lbl)
        up_info.addWidget(self.upload_meta_lbl)

        choose_file_btn = QPushButton("Choose File")
        choose_file_btn.setProperty("class", "primary-btn")
        choose_file_btn.clicked.connect(self._on_choose_bom_file)

        self.remove_bom_btn = QPushButton("Remove")
        self.remove_bom_btn.setProperty("class", "secondary-btn")
        self.remove_bom_btn.setVisible(False)
        self.remove_bom_btn.clicked.connect(self._on_remove_bom)

        up_layout.addWidget(up_icon)
        up_layout.addLayout(up_info, stretch=1)
        up_layout.addWidget(choose_file_btn)
        up_layout.addWidget(self.remove_bom_btn)
        c_layout.addWidget(self.upload_zone)

        # 4. Four Summary Cards in One Horizontal Row
        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        self.val_total_items, card_total = self._make_metric_card(
            "▣", "#dbeafe", "#1d4ed8", "—", "Total BOM Items"
        )
        # self.val_received, card_received = self._make_metric_card(
        #     "✓", "#dcfce7", "#15803d", "—", "Received So Far"
        # )
        self.val_pending, card_pending = self._make_metric_card(
            "◷", "#fef3c7", "#d97706", "—", "Pending"
        )
        self.val_completion, card_completion = self._make_metric_card(
            "▮▮", "#e0e7ff", "#4338ca", "—", "Completion"
        )

        for c in (card_total, card_pending, card_completion):
            cards_row.addWidget(c, stretch=1)
        c_layout.addLayout(cards_row)

        # 5. BOM Data Table Card (occupies main workspace area)
        table_card = QFrame()
        table_card.setProperty("class", "card")
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(14, 12, 14, 12)
        t_layout.setSpacing(8)

        filter_bar = QHBoxLayout()
        self.range_label = QLabel("Showing 0–0 of 0 items")
        self.range_label.setStyleSheet("font-weight: 600; color: #334155;")

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search part number, description, manufacturer...")
        self.search_input.setMinimumWidth(260)
        self.search_input.textChanged.connect(self._on_filter_changed)

        self.status_filter_combo = QComboBox()
        self.status_filter_combo.addItems(["All Statuses", "Pending", "Partial", "Completed"])
        self.status_filter_combo.currentTextChanged.connect(self._on_filter_changed)

        filter_bar.addWidget(self.range_label)
        filter_bar.addStretch()
        filter_bar.addWidget(self.search_input)
        filter_bar.addWidget(self.status_filter_combo)
        t_layout.addLayout(filter_bar)

        # Sub-tabs: BOM Items vs Additional Components
        subtab_row = QHBoxLayout()
        subtab_row.setSpacing(8)

        self.subtab_bom_btn = QPushButton("BOM Items")
        self.subtab_bom_btn.setCheckable(True)
        self.subtab_bom_btn.setChecked(True)
        self.subtab_bom_btn.setProperty("class", "primary-btn")
        self.subtab_bom_btn.clicked.connect(lambda: self._switch_workspace_subtab(0))

        self.subtab_additional_btn = QPushButton("Additional Components (0)")
        self.subtab_additional_btn.setCheckable(True)
        self.subtab_additional_btn.setChecked(False)
        self.subtab_additional_btn.setProperty("class", "secondary-btn")
        self.subtab_additional_btn.clicked.connect(lambda: self._switch_workspace_subtab(1))

        subtab_row.addWidget(self.subtab_bom_btn)
        subtab_row.addWidget(self.subtab_additional_btn)
        subtab_row.addStretch()
        t_layout.addLayout(subtab_row)

        self.workspace_substack = QStackedWidget()

        # --- Sub-tab 0: BOM Table + Pagination ---
        bom_tab_page = QWidget()
        bom_tab_lay = QVBoxLayout(bom_tab_page)
        bom_tab_lay.setContentsMargins(0, 4, 0, 0)
        bom_tab_lay.setSpacing(8)

        self.bom_table = QTableWidget(0, 1)
        self.bom_table.setAlternatingRowColors(True)
        self.bom_table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.bom_table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.bom_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.bom_table.horizontalHeader().setStretchLastSection(False)
        self.bom_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.bom_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        bom_tab_lay.addWidget(self.bom_table, stretch=1)

        page_bar = QHBoxLayout()
        page_bar.setSpacing(6)

        self.btn_first = QPushButton("« First")
        self.btn_prev = QPushButton("< Prev")
        self.btn_next = QPushButton("Next >")
        self.btn_last = QPushButton("Last »")

        for b in (self.btn_first, self.btn_prev, self.btn_next, self.btn_last):
            b.setProperty("class", "page-btn")

        self.btn_first.clicked.connect(lambda: self._go_to_page(1))
        self.btn_prev.clicked.connect(lambda: self._go_to_page(self.current_page - 1))
        self.btn_next.clicked.connect(lambda: self._go_to_page(self.current_page + 1))
        self.btn_last.clicked.connect(lambda: self._go_to_page(self._total_pages()))

        self.page_numbers_layout = QHBoxLayout()
        self.page_numbers_layout.setSpacing(4)

        page_bar.addWidget(self.btn_first)
        page_bar.addWidget(self.btn_prev)
        page_bar.addLayout(self.page_numbers_layout)
        page_bar.addWidget(self.btn_next)
        page_bar.addWidget(self.btn_last)
        page_bar.addStretch()

        page_bar.addWidget(QLabel("Rows per page:"))
        self.page_size_combo = QComboBox()
        self.page_size_combo.addItems(["10", "25", "50", "100"])
        self.page_size_combo.currentTextChanged.connect(self._on_page_size_changed)
        page_bar.addWidget(self.page_size_combo)

        bom_tab_lay.addLayout(page_bar)
        self.workspace_substack.addWidget(bom_tab_page)  # index 0

        # --- Sub-tab 1: Additional Components (Not in BOM) ---
        self.additional_panel = AdditionalComponentsPanel(parent=self)
        self.additional_panel.count_changed.connect(self._on_additional_count_changed)
        self.workspace_substack.addWidget(self.additional_panel)  # index 1

        t_layout.addWidget(self.workspace_substack, stretch=1)
        c_layout.addWidget(table_card, stretch=1)

        # 7. Bottom Action Bar (Exports + Refresh + Start Scanning)
        bottom_bar = QHBoxLayout()
        self.workspace_status_lbl = QLabel("No BOM loaded.")
        self.workspace_status_lbl.setProperty("class", "card-label")

        self.download_checklist_btn = QPushButton("⬇  Download Checklist")
        self.download_checklist_btn.setProperty("class", "secondary-btn")
        self.download_checklist_btn.clicked.connect(self._on_download_updated_bom)

        self.download_shortage_btn = QPushButton("⬇  Shortage List")
        self.download_shortage_btn.setProperty("class", "secondary-btn")
        self.download_shortage_btn.clicked.connect(self._on_download_shortage_bom)

        self.refresh_btn = QPushButton("↻  Refresh")
        self.refresh_btn.setProperty("class", "secondary-btn")
        self.refresh_btn.clicked.connect(self._refresh_bom_table)

        self.start_scan_btn = QPushButton("▶  Start Scanning")
        self.start_scan_btn.setProperty("class", "success-btn")
        self.start_scan_btn.setEnabled(False)
        self.start_scan_btn.clicked.connect(self._on_start_scanning)

        bottom_bar.addWidget(self.workspace_status_lbl)
        bottom_bar.addStretch()
        bottom_bar.addWidget(self.download_checklist_btn)
        bottom_bar.addWidget(self.download_shortage_btn)
        bottom_bar.addWidget(self.refresh_btn)
        bottom_bar.addWidget(self.start_scan_btn)
        c_layout.addLayout(bottom_bar)

        h_layout.addWidget(content, stretch=1)
        return wrapper

    def _make_metric_card(
        self,
        icon_char: str,
        icon_bg: str,
        icon_fg: str,
        initial_val: str,
        label_text: str,
    ) -> tuple[QLabel, QFrame]:
        card = QFrame()
        card.setProperty("class", "card")
        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(14)

        icon = QLabel(icon_char)
        icon.setFixedSize(42, 42)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(
            f"background-color: {icon_bg}; color: {icon_fg}; "
            "border-radius: 21px; font-size: 16px; font-weight: 700;"
        )

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        val_lbl = QLabel(initial_val)
        val_lbl.setProperty("class", "card-value")
        desc_lbl = QLabel(label_text)
        desc_lbl.setProperty("class", "card-label")
        text_col.addWidget(val_lbl)
        text_col.addWidget(desc_lbl)

        layout.addWidget(icon)
        layout.addLayout(text_col)
        layout.addStretch()
        return val_lbl, card

    # ------------------------------------------------------------------
    # Secondary Pages (Settings & About)
    # ------------------------------------------------------------------
    def _build_settings_screen(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(14)

        top = QHBoxLayout()
        back_btn = QPushButton("←  Back to Home")
        back_btn.setProperty("class", "secondary-btn")
        back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        top.addWidget(back_btn)
        top.addStretch()
        layout.addLayout(top)

        card = QFrame()
        card.setProperty("class", "card")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(20, 18, 20, 18)
        c_lay.setSpacing(10)

        t = QLabel("Runtime Storage & Maintenance")
        t.setProperty("class", "page-title")
        c_lay.addWidget(t)

        for name, p in [
            ("AppData Root", str(APP_DATA_DIR)),
            ("Managed BOMs", str(BOMS_DIR)),
            ("SQLite Database", str(DEFAULT_DB_PATH)),
            ("Original Images", str(IMAGES_ORIGINAL_DIR)),
            ("Processed Images", str(IMAGES_PROCESSED_DIR)),
            ("Scan Output", str(OUTPUT_DIR)),
        ]:
            r = QHBoxLayout()
            k = QLabel(f"{name}:")
            k.setMinimumWidth(150)
            k.setStyleSheet("font-weight: 600;")
            v = QLabel(p)
            v.setStyleSheet("color: #475569;")
            r.addWidget(k)
            r.addWidget(v)
            r.addStretch()
            c_lay.addLayout(r)

        self.settings_stats_lbl = QLabel()
        self.settings_stats_lbl.setProperty("class", "card-label")
        self._refresh_settings_stats()
        c_lay.addWidget(self.settings_stats_lbl)

        cleanup_btn = QPushButton("Run 14-Day Image Cleanup")
        cleanup_btn.setProperty("class", "primary-btn")
        cleanup_btn.clicked.connect(self._run_cleanup)
        c_lay.addWidget(cleanup_btn)

        layout.addWidget(card)
        layout.addStretch()
        return page

    def _build_about_screen(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(14)

        top = QHBoxLayout()
        back_btn = QPushButton("←  Back to Home")
        back_btn.setProperty("class", "secondary-btn")
        back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        top.addWidget(back_btn)
        top.addStretch()
        layout.addLayout(top)

        card = QFrame()
        card.setProperty("class", "card")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(20, 18, 20, 18)
        c_lay.setSpacing(10)

        t = QLabel(f"PCB Inventory Scanner ({APP_VERSION})")
        t.setProperty("class", "page-title")
        body = QLabel(
            "Desktop inventory and manufacturing service platform for PCB assembly workflows. "
            "BOM workbooks are stored and updated under %LOCALAPPDATA%\\PCBInventoryScanner\\boms "
            "to keep source files and the code repository clean."
        )
        body.setWordWrap(True)
        body.setProperty("class", "subtitle")

        c_lay.addWidget(t)
        c_lay.addWidget(body)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _set_sidebar_active(self, active_key: str) -> None:
        for k, btn in self.nav_buttons.items():
            btn.setProperty("active", "true" if k == active_key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    # ------------------------------------------------------------------
    # BOM Loading, Summary Cards, Table & Pagination
    # ------------------------------------------------------------------
    def _load_existing_bom_if_present(self) -> None:
        if BOMS_DIR.exists():
            files = sorted(
                BOMS_DIR.glob("*.xlsx"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if files:
                self._activate_bom(files[0], is_new_upload=False)
                return
        self._reset_empty_bom_state()

    def _reset_empty_bom_state(self) -> None:
        self.active_bom_path = None
        self.bom_headers = []
        self.bom_rows = []
        self.filtered_rows = []
        self.bom_header_row = 1
        self.bom_base_col_indices = []
        self.current_page = 1
        self.sheet_combo.clear()
        self.upload_heading_lbl.setText("Upload BOM Excel File")
        self.upload_meta_lbl.setText("Supported formats: .xlsx, .xls  •  Drag & drop or choose file")
        self.remove_bom_btn.setVisible(False)
        self.start_scan_btn.setEnabled(False)
        self.val_total_items.setText("—")
        self.val_pending.setText("—")
        self.val_completion.setText("—")
        self.bom_table.setRowCount(0)
        self.bom_table.setColumnCount(0)
        self.range_label.setText("Showing 0–0 of 0 items")
        self.workspace_status_lbl.setText("Upload an Excel BOM file to begin.")
        self._rebuild_page_buttons()

    def _on_choose_bom_file(self) -> None:
        start_dir = str(Path.home() / "Downloads")
        file_str, _ = QFileDialog.getOpenFileName(
            self,
            "Select BOM Excel File",
            start_dir,
            "Excel Workbooks (*.xlsx *.xls)",
        )
        if file_str:
            self._handle_bom_file_selected(Path(file_str))

    def _handle_bom_file_selected(self, source_path: Path) -> None:
        if source_path.suffix.lower() not in (".xlsx", ".xls"):
            QMessageBox.warning(
                self,
                "Unsupported File Format",
                "Please select a valid Excel workbook (.xlsx or .xls).",
            )
            return
        if not source_path.exists():
            QMessageBox.warning(self, "File Not Found", f"File does not exist:\n{source_path}")
            return

        try:
            managed = import_bom_to_appdata(source_path, overwrite=False)
            self._activate_bom(managed, is_new_upload=True)
        except Exception as exc:
            QMessageBox.critical(self, "Upload Failed", str(exc))

    def _on_remove_bom(self) -> None:
        self._reset_empty_bom_state()

    def _activate_bom(self, bom_path: Path, is_new_upload: bool) -> None:
        self.active_bom_path = bom_path
        size_kb = bom_path.stat().st_size / 1024 if bom_path.exists() else 0.0
        self.upload_heading_lbl.setText(f"✓  {bom_path.name}")
        self.upload_meta_lbl.setText(f"{size_kb:.1f} KB  •  Stored in {bom_path.parent}")
        self.remove_bom_btn.setVisible(True)
        self.start_scan_btn.setEnabled(True)

        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        selected_sheet: str | None = None
        try:
            wb_ro = openpyxl.load_workbook(bom_path, read_only=True)
            for sname in wb_ro.sheetnames:
                if sname.strip().lower() != "not in bom":
                    self.sheet_combo.addItem(sname)
            if self.sheet_combo.count() == 0:
                for sname in wb_ro.sheetnames:
                    self.sheet_combo.addItem(sname)
            wb_ro.close()

            if self.sheet_combo.count() > 0:
                selected_sheet = self.sheet_combo.currentText().strip()
        except Exception as exc:
            QMessageBox.critical(self, "Workbook Error", str(exc))
            self.sheet_combo.blockSignals(False)
            return
        self.sheet_combo.blockSignals(False)

        # Add tracking columns immediately on BOM load so they exist before scanning
        try:
            wb_rw = openpyxl.load_workbook(bom_path)
            ws_rw = (
                wb_rw[selected_sheet]
                if selected_sheet and selected_sheet in wb_rw.sheetnames
                else wb_rw.active
            )

            header_row = 1
            header_markers = {
                "internal part number",
                "manufacturer part number 1",
                "manufacturer part number",
                "part description",
                "quantity",
                "qty",
            }
            for r in range(1, min(25, ws_rw.max_row + 1)):
                row_vals = {
                    str(ws_rw.cell(r, c).value or "").strip().lower()
                    for c in range(1, ws_rw.max_column + 1)
                }
                if row_vals & header_markers:
                    header_row = r
                    break

            self.bom_header_row = header_row
            ensure_tracking_columns(ws_rw, header_row)
            wb_rw.save(bom_path)
            wb_rw.close()
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Tracking Columns Warning",
                f"Could not pre-add tracking columns on load: {exc}",
            )

        self._refresh_bom_table()
        self._ensure_scanned_rows_strip()
        if is_new_upload:
            self.workspace_status_lbl.setText(f"Loaded {bom_path.name}")

    def _refresh_bom_table(self) -> None:
        if not self.active_bom_path or not self.active_bom_path.exists():
            self._reset_empty_bom_state()
            return

        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)

        self.bom_headers = []
        self.bom_rows = []
        self.req_col_idx = None
        self.rec_col_idx = None
        self.rem_col_idx = None
        self.tick_col_idx = None
        self.part_col_idx = None

        try:
            sname = self.sheet_combo.currentText().strip()
            active_cols, raw_rows = read_sheet_rows_formula_safe(self.active_bom_path, sname)

            # Preserve original BOM columns before ensuring trailing tracking columns
            self.bom_base_col_indices = [col_idx for col_idx, _ in active_cols]
            header_row_guess = (raw_rows[0][0] - 1) if raw_rows else 1

            wb_track = openpyxl.load_workbook(self.active_bom_path)
            ws_track = (
                wb_track[sname]
                if sname and sname in wb_track.sheetnames
                else wb_track.active
            )

            # Locate header row containing known BOM header names
            header_row = max(1, min(header_row_guess, ws_track.max_row))
            known_headers = {h.strip().lower() for _, h in active_cols if h}
            for r in range(1, min(40, ws_track.max_row + 1)):
                row_texts = {
                    str(ws_track.cell(r, c).value or "").strip().lower()
                    for c in range(1, ws_track.max_column + 1)
                }
                if known_headers & row_texts:
                    header_row = r
                    break

            self.bom_header_row = header_row
            rec_excel_col, exists_excel_col = ensure_tracking_columns(ws_track, header_row)
            wb_track.save(self.active_bom_path)
            wb_track.close()

            # Re-read with tracking columns included and formula fallbacks applied
            active_cols, clean_rows = read_sheet_rows_formula_safe(self.active_bom_path, sname)
            structural_rows = _filter_bom_rows_structurally(clean_rows, len(active_cols))

            self.bom_headers = [h for _, h in active_cols]
            for idx, (col_idx, h) in enumerate(active_cols):
                hl = " ".join(h.lower().strip().split())
                if self.rec_col_idx is None and (
                    col_idx == rec_excel_col or "received" in hl or hl.startswith("rec")
                ):
                    self.rec_col_idx = idx
                elif self.req_col_idx is None and (
                    hl in ("quantity", "qty", "required qty", "order qty")
                    or "required" in hl
                    or hl == "qty"
                ):
                    self.req_col_idx = idx
                elif self.rem_col_idx is None and ("remaining" in hl or hl.startswith("rem")):
                    self.rem_col_idx = idx
                elif self.tick_col_idx is None and (
                    col_idx == exists_excel_col
                    or hl in ("exists on inventory", "exists in inventory", "matched", "status", "tick", "match")
                    or "matched" in hl
                    or "status" in hl
                ):
                    self.tick_col_idx = idx
                elif self.part_col_idx is None and (
                    "manufacturer part number" in hl
                    or "internal part number" in hl
                    or hl in ("part number", "mpn", "pn")
                ):
                    self.part_col_idx = idx

            completed_count = 0

            for excel_r_idx, raw_vals in structural_rows:
                formatted = [_format_cell_value(v) for v in raw_vals]
                req_val = (
                    _parse_number(formatted[self.req_col_idx])
                    if self.req_col_idx is not None and self.req_col_idx < len(formatted)
                    else None
                )
                rec_val = (
                    _parse_number(formatted[self.rec_col_idx])
                    if self.rec_col_idx is not None and self.rec_col_idx < len(formatted)
                    else None
                )
                rec_num = rec_val if rec_val is not None else 0.0

                tick_text = (
                    formatted[self.tick_col_idx]
                    if self.tick_col_idx is not None and self.tick_col_idx < len(formatted)
                    else ""
                )

                has_tick = (
                    "✓" in tick_text
                    or tick_text.strip().lower() in {"yes", "true", "1"}
                    or "complet" in tick_text.lower()
                )

                if req_val is not None and req_val > 0:
                    if rec_num >= req_val:
                        status_norm = "Completed"
                        completed_count += 1
                    elif rec_num > 0 or has_tick:
                        status_norm = "Partial"
                    else:
                        status_norm = "Pending"
                else:
                    if rec_num > 0 or has_tick:
                        status_norm = "Completed"
                        completed_count += 1
                    else:
                        status_norm = "Pending"

                self.bom_rows.append(
                    {
                        "excel_row": excel_r_idx,
                        "values": formatted,
                        "status": status_norm,
                        "req": req_val,
                        "rec": rec_num,
                    }
                )

            item_count = len(self.bom_rows)
            pending_items = max(0, item_count - completed_count)
            pct = int(round((completed_count / item_count) * 100)) if item_count else 0

            self.val_total_items.setText(f"{item_count:,}")
            self.val_pending.setText(f"{pending_items:,}")
            self.val_completion.setText(f"{pct}%")

        except Exception as exc:
            QMessageBox.critical(self, "BOM Parse Error", str(exc))
            return

        self._apply_filter_and_paginate(reset_page=True)
    def _on_filter_changed(self) -> None:
        self._apply_filter_and_paginate(reset_page=True)

    def _on_page_size_changed(self, text: str) -> None:
        try:
            self.rows_per_page = int(text)
        except ValueError:
            self.rows_per_page = 10
        self._apply_filter_and_paginate(reset_page=True)

    def _total_pages(self) -> int:
        if not self.filtered_rows:
            return 1
        return max(1, (len(self.filtered_rows) + self.rows_per_page - 1) // self.rows_per_page)

    def _go_to_page(self, page_num: int) -> None:
        max_p = self._total_pages()
        self.current_page = max(1, min(page_num, max_p))
        self._render_current_page()

    def _apply_filter_and_paginate(self, reset_page: bool = False) -> None:
        q = self.search_input.text().strip().lower()
        st = self.status_filter_combo.currentText()

        self.filtered_rows = [
            row
            for row in self.bom_rows
            if (st == "All Statuses" or row["status"] == st)
            and (not q or any(q in cell.lower() for cell in row["values"]))
        ]

        if reset_page:
            self.current_page = 1
        else:
            self.current_page = min(self.current_page, self._total_pages())

        self._render_current_page()

    def _render_current_page(self) -> None:
        # Remove leftover cell widgets and spans from previous sheet/page renders
        self.bom_table.clearSpans()
        for r in range(self.bom_table.rowCount()):
            for c in range(self.bom_table.columnCount()):
                if self.bom_table.cellWidget(r, c) is not None:
                    self.bom_table.removeCellWidget(r, c)

        num_cols = len(self.bom_headers)
        self.bom_table.setColumnCount(num_cols)
        if num_cols:
            self.bom_table.setHorizontalHeaderLabels(self.bom_headers)

        total_filtered = len(self.filtered_rows)
        if total_filtered == 0:
            self.bom_table.setRowCount(0)
            self.range_label.setText(f"Showing 0–0 of {len(self.bom_rows)} items")
            self._rebuild_page_buttons()
            return

        start_idx = (self.current_page - 1) * self.rows_per_page
        end_idx = min(start_idx + self.rows_per_page, total_filtered)
        page_rows = self.filtered_rows[start_idx:end_idx]

        valid_rec_col = (
            self.rec_col_idx if self.rec_col_idx is not None and self.rec_col_idx < num_cols else None
        )
        valid_tick_col = (
            self.tick_col_idx if self.tick_col_idx is not None and self.tick_col_idx < num_cols else None
        )

        header = self.bom_table.horizontalHeader()
        header.setMinimumSectionSize(110)
        for col_i, h_name in enumerate(self.bom_headers):
            hl = h_name.lower()
            if valid_rec_col is not None and col_i == valid_rec_col:
                w = 135
            elif "desc" in hl:
                w = 260
            elif "part" in hl or "pn" in hl or "mpn" in hl:
                w = 210
            elif "manuf" in hl or "mfr" in hl:
                w = 160
            else:
                w = 135
            self.bom_table.setColumnWidth(col_i, w)

        self.bom_table.setRowCount(len(page_rows))
        for r_i, row in enumerate(page_rows):
            self.bom_table.setRowHeight(r_i, 36)
            row_vals = list(row.get("values") or [])
            if len(row_vals) < num_cols:
                row_vals.extend([""] * (num_cols - len(row_vals)))

            for c_i in range(num_cols):
                text_val = str(row_vals[c_i] or "")

                if valid_rec_col is not None and c_i == valid_rec_col:
                    item = QTableWidgetItem("")
                    item.setToolTip(text_val)
                    item.setFlags(item.flags() ^ Qt.ItemFlag.ItemIsEditable)
                    if c_i == 0:
                        item.setData(Qt.ItemDataRole.UserRole, row)
                    self.bom_table.setItem(r_i, c_i, item)
                    self.bom_table.setCellWidget(
                        r_i, c_i, self._make_received_qty_cell_widget(row, start_idx + r_i)
                    )
                    continue

                display_text = text_val
                if valid_tick_col is not None and c_i == valid_tick_col:
                    has_qty = (row.get("rec") or 0) > 0 or "✓" in text_val
                    display_text = "✓" if has_qty else ""

                item = QTableWidgetItem(display_text)
                item.setToolTip(display_text)
                item.setFlags(item.flags() ^ Qt.ItemFlag.ItemIsEditable)
                if c_i == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row)

                if c_i in (self.req_col_idx, self.rem_col_idx):
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )

                if valid_tick_col is not None and c_i == valid_tick_col:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter
                    )
                    tick_font = item.font()
                    tick_font.setBold(True)
                    tick_font.setPointSize(max(tick_font.pointSize(), 11))
                    item.setFont(tick_font)

                    if row["status"] == "Completed":
                        item.setBackground(QColor("#dcfce7"))
                        item.setForeground(QColor("#15803d"))
                    elif row["status"] == "Partial":
                        item.setBackground(QColor("#fef3c7"))
                        item.setForeground(QColor("#b45309"))
                    else:
                        item.setBackground(QColor("#fef3c7"))
                        item.setForeground(QColor("#d97706"))

                self.bom_table.setItem(r_i, c_i, item)

        self.range_label.setText(
            f"Showing {start_idx + 1}–{end_idx} of {total_filtered} items"
        )
        self._rebuild_page_buttons()

    def _clear_temp_row_highlight(self, table_row: int) -> None:
        if table_row < 0 or table_row >= self.bom_table.rowCount():
            return
        transparent = QColor(0, 0, 0, 0)
        for c in range(self.bom_table.columnCount()):
            if c == self.tick_col_idx:
                continue
            cell_item = self.bom_table.item(table_row, c)
            if cell_item is not None:
                cell_item.setBackground(transparent)

    def _show_not_in_bom_popup(
        self,
        part_label: str = "",
        duration_ms: int = 5000,
    ) -> None:
        detail = f" ({part_label})" if part_label else ""
        message = (
            f"Item{detail} does not exist in the BOM list. "
            "You can find the details of the scanned item in the Additional Components tab."
        )

        if getattr(self, "_bom_toast_frame", None) is not None:
            self._bom_toast_frame.hide()
            self._bom_toast_frame.deleteLater()
            self._bom_toast_frame = None

        toast = QFrame(self)
        toast.setObjectName("BomNotFoundToast")
        toast.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        toast.setStyleSheet(
            """
            QFrame#BomNotFoundToast {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #F59E0B;
                border-radius: 8px;
                padding: 10px 14px;
            }
            QLabel {
                color: #F8FAFC;
                font-size: 12px;
                background: transparent;
                border: none;
            }
            QPushButton {
                background-color: #F59E0B;
                color: #0F172A;
                font-weight: bold;
                font-size: 11px;
                border: none;
                border-radius: 5px;
                padding: 5px 10px;
            }
            QPushButton:hover {
                background-color: #FBBF24;
            }
            """
        )

        layout = QHBoxLayout(toast)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(12)

        lbl = QLabel(message, toast)
        lbl.setWordWrap(True)
        layout.addWidget(lbl, stretch=1)

        if hasattr(self, "bom_tabs") and hasattr(self, "additional_tab_index"):
            go_btn = QPushButton("Open Tab", toast)

            def _open_additional_tab() -> None:
                self.bom_tabs.setCurrentIndex(self.additional_tab_index)
                if getattr(self, "_bom_toast_frame", None) is not None:
                    self._bom_toast_frame.close()
                    self._bom_toast_frame = None

            go_btn.clicked.connect(_open_additional_tab)
            layout.addWidget(go_btn)

        max_w = min(680, max(360, self.width() - 60))
        toast.setFixedWidth(max_w)
        toast.adjustSize()

        x_pos = max(20, (self.width() - toast.width()) // 2)
        y_pos = max(20, self.height() - toast.height() - 68)
        toast.move(x_pos, y_pos)
        toast.show()
        toast.raise_()

        self._bom_toast_frame = toast

        def _dismiss_toast() -> None:
            current = getattr(self, "_bom_toast_frame", None)
            if current is toast:
                self._bom_toast_frame = None
                toast.close()

        QTimer.singleShot(duration_ms, _dismiss_toast)

    def _ensure_scanned_rows_strip(self) -> ScannedRowsStrip:
        strip = getattr(self, "_scanned_rows_strip", None)
        if strip is None:
            strip = ScannedRowsStrip(None)
            fallback_layout = self.layout() if callable(getattr(self, "layout", None)) else None
            strip.mount_above_widget(
                getattr(self, "bom_table", None),
                fallback_layout=fallback_layout,
            )
            self._scanned_rows_strip = strip
        return strip

    # def _handle_scan_bom_match(self, matched_row: dict[str, Any]) -> None:
    #     if not isinstance(matched_row, dict):
    #         return

    #     self._refresh_bom_table()

    #     ui_row_num = self._resolve_ui_row_number(matched_row)
    #     if ui_row_num is None or ui_row_num <= 0:
    #         return

    #     nested = (
    #         matched_row.get("bom_match")
    #         if isinstance(matched_row.get("bom_match"), dict)
    #         else {}
    #     )
    #     part_no = str(
    #         matched_row.get("part_no")
    #         or matched_row.get("matched_part")
    #         or nested.get("part_no")
    #         or ""
    #     ).strip()

    #     self._ensure_scanned_rows_strip().append_row(row_num=ui_row_num, part_no=part_no)

    def _resolve_ui_row_number(self, matched_row: dict[str, Any]) -> int | None:
        nested = (
            matched_row.get("bom_match")
            if isinstance(matched_row.get("bom_match"), dict)
            else matched_row.get("match")
            if isinstance(matched_row.get("match"), dict)
            else {}
        )
        raw_row = (
            matched_row.get("matched_row")
            if matched_row.get("matched_row") is not None
            else matched_row.get("excel_row")
            if matched_row.get("excel_row") is not None
            else nested.get("matched_row", nested.get("excel_row"))
        )
        part_no = str(
            matched_row.get("part_no")
            or matched_row.get("matched_part")
            or nested.get("matched_part_number")
            or nested.get("part_no")
            or nested.get("matched_part")
            or ""
        ).strip().lower()

        bom_rows = getattr(self, "bom_rows", None)
        if isinstance(bom_rows, list):
            for idx, item in enumerate(bom_rows, start=1):
                if not isinstance(item, dict):
                    continue
                for key in ("matched_row", "excel_row", "row"):
                    if raw_row is not None and item.get(key) is not None and str(item.get(key)) == str(raw_row):
                        ui_num = item.get("#") or item.get("ui_row") or idx
                        try:
                            return int(ui_num)
                        except (TypeError, ValueError):
                            return idx
                if part_no:
                    item_vals = " ".join(str(v or "").lower() for v in item.values())
                    if part_no in item_vals:
                        ui_num = item.get("#") or item.get("ui_row") or idx
                        try:
                            return int(ui_num)
                        except (TypeError, ValueError):
                            return idx

        table = getattr(self, "bom_table", None)
        if table is not None and hasattr(table, "rowCount") and part_no:
            for r in range(table.rowCount()):
                for c in range(table.columnCount()):
                    cell = table.item(r, c)
                    if cell and part_no in cell.text().strip().lower():
                        first_col = table.item(r, 1) or table.item(r, 0)
                        if first_col and first_col.text().strip().isdigit():
                            return int(first_col.text().strip())
                        return r + 1

        try:
            return int(raw_row) if raw_row is not None else None
        except (TypeError, ValueError):
            return None

    def _handle_scan_bom_match(self, matched_row: dict[str, Any]) -> None:
        if not isinstance(matched_row, dict):
            return

        self._refresh_bom_table()

        raw_row = matched_row.get("matched_row", matched_row.get("excel_row"))
        ui_row_num = self._resolve_ui_row_number(matched_row)
        print(f"[STRIP DEBUG] raw_row={raw_row} -> ui_row_num={ui_row_num}")
        if ui_row_num is None or ui_row_num <= 0:
            return

        part_no = str(matched_row.get("part_no") or "").strip()
        self._ensure_scanned_rows_strip().append_row(row_num=ui_row_num, part_no=part_no)

    def _handle_scan_not_in_bom(self, scan_out: dict[str, Any]) -> None:
        record = build_additional_component_record(scan_out)
        if hasattr(self, "additional_panel") and hasattr(self.additional_panel, "add_item"):
            self.additional_panel.add_item(record)

        self._show_not_in_bom_popup(
            part_label=record.get("part_no") or "",
            duration_ms=5000,
        )

    

    def _record_scanned_bom_row(self, row_num: Any, part_no: str = "") -> None:
        if row_num is None:
            return
        try:
            num = int(row_num)
        except (TypeError, ValueError):
            return
        if num <= 0:
            return
        self._ensure_scanned_rows_strip().append_row(row_num=num, part_no=str(part_no or "").strip())


    def _rebuild_page_buttons(self) -> None:
        while self.page_numbers_layout.count():
            child = self.page_numbers_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        tot_pages = self._total_pages()
        cur = self.current_page

        self.btn_first.setEnabled(cur > 1)
        self.btn_prev.setEnabled(cur > 1)
        self.btn_next.setEnabled(cur < tot_pages)
        self.btn_last.setEnabled(cur < tot_pages)

        window = 5
        start_p = max(1, cur - window // 2)
        end_p = min(tot_pages, start_p + window - 1)
        start_p = max(1, end_p - window + 1)

        for p in range(start_p, end_p + 1):
            p_btn = QPushButton(str(p))
            p_btn.setProperty("class", "page-btn")
            p_btn.setProperty("current", "true" if p == cur else "false")
            p_btn.clicked.connect(lambda _checked=False, target=p: self._go_to_page(target))
            self.page_numbers_layout.addWidget(p_btn)

    def _on_scan_item_done(self, out: dict[str, Any]) -> None:
        if not isinstance(out, dict):
            return
        bom_info = out.get("bom_match")
        if isinstance(bom_info, dict) and bom_info.get("not_in_bom_logged"):
            self._handle_scan_not_in_bom(out)
            return

        if isinstance(bom_info, dict) and (
            bom_info.get("matched")
            or bom_info.get("tick_written")
            or bom_info.get("matched_row") is not None
            or bom_info.get("excel_row") is not None
        ):
            raw_row = (
                bom_info.get("matched_row")
                if bom_info.get("matched_row") is not None
                else bom_info.get("excel_row")
                if bom_info.get("excel_row") is not None
                else bom_info.get("row", bom_info.get("row_number"))
            )
            matched_row = {
                "matched_row": raw_row,
                "excel_row": raw_row,
                "sheet": bom_info.get("sheet") or bom_info.get("sheet_name") or out.get("sheet"),
                "part_no": (
                    bom_info.get("matched_part_number")
                    or bom_info.get("part_no")
                    or bom_info.get("matched_part")
                    or ""
                ),
            }
            print("[STRIP DEBUG] _on_scan_item_done ->", matched_row)
            self._handle_scan_bom_match(matched_row)



    # ------------------------------------------------------------------
    # Scanning & Storage Actions
    # ------------------------------------------------------------------
    def _on_start_scanning(self) -> None:
        if not self.active_bom_path or not self.active_bom_path.exists():
            QMessageBox.warning(self, "No BOM Loaded", "Upload a BOM Excel file first.")
            return

        if self.worker is not None and self.worker.isRunning():
            return

        img_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Component Packet Image",
            str(Path.home() / "Downloads"),
            "Images (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff)",
        )
        if not img_path:
            return

        self.progress_dialog = None
        self.start_scan_btn.setEnabled(False)

        self.worker = ScanQueueWorker(
            image_source=img_path,
            engine="gemini",
            model="gemini-3.5-flash-lite",
            bom_path=self.active_bom_path,
            sheet_name=self.sheet_combo.currentText().strip(),
            part_col=None,
            no_confirm=True,
            parent=self,
        )
        self.worker.finished_run.connect(self._on_scan_done)
        self.worker.failed.connect(self._on_scan_error)
        self.worker.item_done.connect(self._on_scan_item_done)
        self.worker.start()


    def _on_scan_status(self, msg: str) -> None:
        self.workspace_status_lbl.setText(msg)
        if self.progress_dialog:
            self.progress_dialog.setLabelText(msg)

    def _on_scan_done(self, summary: dict[str, Any]) -> None:
        if self.progress_dialog:
            self.progress_dialog.close()
            self.progress_dialog = None
        self.start_scan_btn.setEnabled(True)
        self.workspace_status_lbl.setText(
            f"Scan complete: {summary.get('processed', 0)}/{summary.get('total', 0)} processed, "
            f"{summary.get('bom_updated', 0)} BOM rows updated."
        )
        self._refresh_bom_table()
        self._refresh_settings_stats()

    def _on_scan_error(self, err: str) -> None:
        if self.progress_dialog:
            self.progress_dialog.close()
            self.progress_dialog = None
        self.start_scan_btn.setEnabled(True)
        self.workspace_status_lbl.setText(f"Scan error: {err}")
        QMessageBox.critical(self, "Scan Error", err)

    def _refresh_settings_stats(self) -> None:
        orig_n = len(list(IMAGES_ORIGINAL_DIR.glob("*"))) if IMAGES_ORIGINAL_DIR.exists() else 0
        proc_n = len(list(IMAGES_PROCESSED_DIR.glob("*"))) if IMAGES_PROCESSED_DIR.exists() else 0
        bom_n = len(list(BOMS_DIR.glob("*.xlsx"))) if BOMS_DIR.exists() else 0
        self.settings_stats_lbl.setText(
            f"Original Images: {orig_n}  •  Processed Images: {proc_n}  •  BOMs in AppData: {bom_n}"
        )

    def _run_cleanup(self) -> None:
        cleanup_images_older_than()
        self._refresh_settings_stats()
        QMessageBox.information(self, "Cleanup Complete", "14-day image cleanup finished.")

    def _switch_workspace_subtab(self, index: int) -> None:
        self.workspace_substack.setCurrentIndex(index)
        is_bom = index == 0
        self.subtab_bom_btn.setChecked(is_bom)
        self.subtab_additional_btn.setChecked(not is_bom)
        self.subtab_bom_btn.setProperty("class", "primary-btn" if is_bom else "secondary-btn")
        self.subtab_additional_btn.setProperty("class", "primary-btn" if not is_bom else "secondary-btn")
        for btn in (self.subtab_bom_btn, self.subtab_additional_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_additional_count_changed(self, count: int) -> None:
        self.subtab_additional_btn.setText(f"Additional Components ({count})")

    def _make_received_qty_cell_widget(self, row_data: dict[str, Any], filtered_idx: int = 0)-> QWidget:
        cell_widget = QWidget()
        layout = QHBoxLayout(cell_widget)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(6)

        rec_val = row_data.get("rec", 0)
        rec_text = (
            str(int(rec_val))
            if float(rec_val).is_integer()
            else f"{float(rec_val):g}"
        )

        qty_lbl = QLabel(rec_text)
        qty_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        qty_lbl.setStyleSheet("font-weight: 600; color: #0F172A;")

        edit_btn = QPushButton("Edit")
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.setFixedHeight(24)
        edit_btn.setStyleSheet(
            "QPushButton { background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; "
            "border-radius: 5px; padding: 0 8px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: #DBEAFE; }"
        )
        edit_btn.clicked.connect(
            lambda _=False, r=row_data, idx=filtered_idx: self._on_edit_row_received_qty(r, idx)
        )

        layout.addWidget(qty_lbl, stretch=1)
        layout.addWidget(edit_btn)
        return cell_widget

    def _on_edit_row_received_qty(self, row_data: dict[str, Any], filtered_idx: int = 0) -> None:
        if not self.active_bom_path or not self.active_bom_path.exists():
            QMessageBox.information(self, "No BOM Loaded", "Load a BOM Excel file first.")
            return

        current_qty = int(float(row_data.get("rec") or 0))
        all_cells = [str(v).strip() for v in (row_data.get("values") or [])]
        non_empty_cells = [v for v in all_cells if v]

        part_hint = (
            all_cells[self.part_col_idx]
            if self.part_col_idx is not None
            and self.part_col_idx < len(all_cells)
            and all_cells[self.part_col_idx]
            else (
                non_empty_cells[1]
                if len(non_empty_cells) > 1
                else (non_empty_cells[0] if non_empty_cells else f"Item {filtered_idx + 1}")
            )
        )

        new_int, ok = QInputDialog.getInt(
            self,
            "Edit Received Qty",
            f"Enter Received Qty for {part_hint}:",
            current_qty,
            0,
            10_000_000,
            1,
        )
        if not ok:
            return

        new_qty = float(new_int)
        qty_to_write = int(new_qty) if new_qty.is_integer() else new_qty
        req_val = _parse_number(row_data.get("req"))
        is_complete = (
            new_qty > 0
            and (req_val is None or req_val <= 0 or new_qty >= req_val)
        )
        tick_text = "✓" if new_qty > 0 else ""

        try:
            wb = openpyxl.load_workbook(self.active_bom_path)
            try:
                sname = self.sheet_combo.currentText().strip()
                ws = wb[sname] if sname and sname in wb.sheetnames else wb.active

                header_row = max(1, int(getattr(self, "bom_header_row", 1) or 1))
                rec_excel_col, exists_excel_col = ensure_tracking_columns(ws, header_row)

                # Use stored excel_row directly so editing row 77 never hits row 73
                excel_row: int | None = row_data.get("excel_row")
                if excel_row is None:
                    skip_tokens = {"dnp", "✓", "partial", "yes", "no", "true", "false"}
                    candidates: list[str] = []
                    if (
                        self.part_col_idx is not None
                        and self.part_col_idx < len(all_cells)
                        and all_cells[self.part_col_idx]
                        and all_cells[self.part_col_idx].lower() not in skip_tokens
                    ):
                        candidates.append(all_cells[self.part_col_idx])

                    for v in non_empty_cells:
                        if (
                            v not in candidates
                            and v.lower() not in skip_tokens
                            and _parse_number(v) is None
                        ):
                            candidates.append(v)

                    start_r = min(header_row + 1, ws.max_row)
                    for cand in candidates:
                        cand_norm = " ".join(cand.lower().split())
                        for r in range(start_r, ws.max_row + 1):
                            for c in range(1, ws.max_column + 1):
                                if c in (rec_excel_col, exists_excel_col):
                                    continue
                                cell_val = ws.cell(r, c).value
                                if (
                                    cell_val is not None
                                    and " ".join(str(cell_val).strip().lower().split()) == cand_norm
                                ):
                                    excel_row = r
                                    break
                            if excel_row is not None:
                                break
                        if excel_row is not None:
                            break

                if excel_row is None:
                    raise ValueError(
                        f"Could not find matching row in Excel for '{part_hint}'."
                    )

                rec_cell = ws.cell(excel_row, rec_excel_col)
                rec_cell.value = qty_to_write
                rec_cell.alignment = Alignment(horizontal="right", vertical="center")

                tick_cell = ws.cell(excel_row, exists_excel_col)
                tick_cell.alignment = Alignment(horizontal="center", vertical="center")

                if new_qty <= 0:
                    rec_cell.font = Font(name="Calibri", size=10, bold=False, color="0F172A")
                    rec_cell.fill = PatternFill(fill_type=None)
                    tick_cell.value = None
                    tick_cell.font = Font(name="Calibri", size=11, bold=False, color="0F172A")
                    tick_cell.fill = PatternFill(fill_type=None)
                elif is_complete:
                    rec_cell.font = Font(name="Calibri", size=10, bold=True, color="15803D")
                    rec_cell.fill = PatternFill(
                        start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"
                    )
                    tick_cell.value = "✓"
                    tick_cell.font = Font(name="Calibri", size=12, bold=True, color="15803D")
                    tick_cell.fill = PatternFill(
                        start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"
                    )
                else:
                    rec_cell.font = Font(name="Calibri", size=10, bold=True, color="B45309")
                    rec_cell.fill = PatternFill(
                        start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"
                    )
                    tick_cell.value = "✓"
                    tick_cell.font = Font(name="Calibri", size=12, bold=True, color="B45309")
                    tick_cell.fill = PatternFill(
                        start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"
                    )

                wb.save(self.active_bom_path)
            finally:
                wb.close()

            # Sync in-memory row dictionary immediately
            row_data["rec"] = new_qty
            vals_list = row_data.get("values")
            if isinstance(vals_list, list):
                if self.rec_col_idx is not None and self.rec_col_idx < len(vals_list):
                    vals_list[self.rec_col_idx] = str(qty_to_write)
                if self.tick_col_idx is not None and self.tick_col_idx < len(vals_list):
                    vals_list[self.tick_col_idx] = tick_text

            if new_qty <= 0:
                row_data["status"] = "Pending"
            elif is_complete:
                row_data["status"] = "Completed"
            else:
                row_data["status"] = "Partial"

            self.workspace_status_lbl.setText(
                f"Updated Received Qty to {new_qty:g} for {part_hint} (row {excel_row})."
            )
            self._refresh_bom_table()
        except Exception as exc:
            QMessageBox.critical(self, "Update Failed", str(exc))

    def _on_download_updated_bom(self) -> None:
        if not self.active_bom_path or not self.active_bom_path.exists():
            QMessageBox.information(self, "No BOM Loaded", "Load a BOM Excel file first.")
            return

        default_name = f"{self.active_bom_path.stem}_checklist.xlsx"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Updated BOM Checklist",
            str(self.active_bom_path.parent / default_name),
            "Excel Files (*.xlsx)",
        )
        if not file_path:
            return

        try:
            sname = self.sheet_combo.currentText().strip() or None
            out = export_updated_bom(
                self.active_bom_path, Path(file_path), sheet_name=sname
            )
            self.workspace_status_lbl.setText(f"Exported checklist to {out.name}.")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _on_download_shortage_bom(self) -> None:
        if not self.active_bom_path or not self.active_bom_path.exists():
            QMessageBox.information(self, "No BOM Loaded", "Load a BOM Excel file first.")
            return

        default_name = f"{self.active_bom_path.stem}_shortage_components.xlsx"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Shortage Components Sheet",
            str(self.active_bom_path.parent / default_name),
            "Excel Files (*.xlsx)",
        )
        if not file_path:
            return

        try:
            sname = self.sheet_combo.currentText().strip() or None
            base_cols = getattr(self, "bom_base_col_indices", [])
            if not base_cols:
                raise ValueError("Original BOM column indices were not recorded.")

            req_excel_col = (
                self.bom_base_col_indices[self.req_col_idx]
                if self.req_col_idx is not None
                and self.req_col_idx < len(self.bom_base_col_indices)
                else None
            )

            # Find actual Excel column for Received Quantity
            wb_tmp = openpyxl.load_workbook(self.active_bom_path, read_only=True)
            ws_tmp = wb_tmp[sname] if sname and sname in wb_tmp.sheetnames else wb_tmp.active
            header_row = getattr(self, "bom_header_row", 1)
            rec_excel_col: int | None = None
            for c in range(1, ws_tmp.max_column + 1):
                h = str(ws_tmp.cell(header_row, c).value or "").strip().lower()
                if h in {"received quantity", "received qty"}:
                    rec_excel_col = c
                    break
            wb_tmp.close()

            out, count = export_shortage_bom(
                source_path=self.active_bom_path,
                dest_path=Path(file_path),
                header_row=header_row,
                base_col_indices=base_cols,
                req_col_idx=req_excel_col,
                rec_col_idx=rec_excel_col,
                sheet_name=sname,
            )
            self.workspace_status_lbl.setText(
                f"Exported {count} shortage item(s) to {out.name}."
            )
        except Exception as exc:
            QMessageBox.critical(self, "Shortage Export Failed", str(exc))

    def _apply_focus_and_scroll() -> None:
        if not (0 <= table_row < self.bom_table.rowCount()):
            return
        self.bom_table.clearSelection()
        self.bom_table.selectRow(table_row)
        self.bom_table.setCurrentCell(table_row, 0)
        first_item = self.bom_table.item(table_row, 0)
        if first_item is not None:
            self.bom_table.scrollToItem(
                first_item,
                self.bom_table.ScrollHint.PositionAtCenter,
            )
        highlight_bg = QColor("#dbeafe")
        for c in range(self.bom_table.columnCount()):
            cell_item = self.bom_table.item(table_row, c)
            if cell_item is not None and c != self.tick_col_idx:
                cell_item.setBackground(highlight_bg)
        QTimer.singleShot(
            1800,
            lambda r=table_row: self._clear_temp_row_highlight(r),
        )
        QTimer.singleShot(0, _apply_focus_and_scroll)
        return True
        
    def _sync_scanned_rows_from_loaded_bom(self) -> None:
        rows = getattr(self, "bom_rows", None) or []
        for item in rows:
            if not isinstance(item, dict):
                continue
            excel_row = item.get("excel_row", item.get("row", item.get("row_number")))
            rec_qty = item.get("received_qty", item.get("received", 0))
            status_val = str(item.get("status", "")).strip().lower()
            try:
                has_qty = float(rec_qty) > 0
            except (TypeError, ValueError):
                has_qty = False
            if has_qty or status_val in {"scanned", "matched", "completed", "done"}:
                self._record_scanned_bom_row(
                    excel_row,
                    part_no=str(item.get("part_no") or item.get("internal_part_number") or ""),
                )

def run_app() -> None:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    run_app()