from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QScrollArea,
    QSizePolicy,
    QWidget,
)


class ScannedRowsStrip(QFrame):
    """Thin horizontal scrollable strip displaying scanned BOM row blocks left-to-right."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._chips: dict[int, QLabel] = {}
        self._build_ui()

    def _find_layout_containing(self, root: QWidget | None, target: QWidget) -> tuple[QLayout | None, int]:
        if root is None:
            return None, -1
        layout = root.layout()
        if layout is not None:
            idx = layout.indexOf(target)
            if idx >= 0:
                return layout, idx
            for i in range(layout.count()):
                item = layout.itemAt(i)
                child_layout = item.layout() if item is not None else None
                if child_layout is not None:
                    found, child_idx = self._search_sublayout(child_layout, target)
                    if found is not None:
                        return found, child_idx
        return None, -1

    def _search_sublayout(self, layout: QLayout, target: QWidget) -> tuple[QLayout | None, int]:
        idx = layout.indexOf(target)
        if idx >= 0:
            return layout, idx
        for i in range(layout.count()):
            item = layout.itemAt(i)
            child_layout = item.layout() if item is not None else None
            if child_layout is not None:
                found, child_idx = self._search_sublayout(child_layout, target)
                if found is not None:
                    return found, child_idx
        return None, -1

    def _build_ui(self) -> None:
        self.setObjectName("ScannedRowsStrip")
        self.setFixedHeight(40)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            """
            QFrame#ScannedRowsStrip {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 6px;
            }
            QScrollArea#ScannedRowsScroll {
                border: none;
                background: transparent;
            }
            QScrollBar:horizontal {
                height: 5px;
                background: #F1F5F9;
                border-radius: 2px;
                margin: 0px;
            }
            QScrollBar::handle:horizontal {
                background: #94A3B8;
                border-radius: 2px;
                min-width: 28px;
            }
            QScrollBar::handle:horizontal:hover {
                background: #64748B;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0px;
            }
            """
        )

        outer_layout = QHBoxLayout(self)
        outer_layout.setContentsMargins(10, 4, 10, 4)
        outer_layout.setSpacing(8)

        title_lbl = QLabel("Scanned Rows:", self)
        title_lbl.setStyleSheet("color: #475569; font-weight: 500; font-size: 11px;")
        outer_layout.addWidget(title_lbl)

        self._scroll_area = QScrollArea(self)
        self._scroll_area.setObjectName("ScannedRowsScroll")
        self._scroll_area.setWidgetResizable(False)
        self._scroll_area.setFixedHeight(32)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self._inner_widget = QWidget(self._scroll_area)
        self._inner_widget.setFixedHeight(26)
        self._inner_widget.setStyleSheet("background: transparent;")

        self._chips_layout = QHBoxLayout(self._inner_widget)
        self._chips_layout.setContentsMargins(0, 1, 8, 1)
        self._chips_layout.setSpacing(6)
        self._chips_layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self._chips_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._scroll_area.setWidget(self._inner_widget)
        outer_layout.addWidget(self._scroll_area, stretch=1)

    def mount_above_widget(
        self,
        target_widget: QWidget | None,
        fallback_layout: QLayout | None = None,
    ) -> None:
        """Mount this strip directly above `target_widget` in whichever layout owns it."""
        if target_widget is not None:
            parent = target_widget.parentWidget()
            while parent is not None:
                target_layout, idx = self._find_layout_containing(parent, target_widget)
                if target_layout is not None and idx >= 0:
                    if target_layout.indexOf(self) < 0:
                        target_layout.insertWidget(idx, self, 0)
                    self.show()
                    return
                parent = parent.parentWidget()

        if fallback_layout is not None and fallback_layout.indexOf(self) < 0:
            fallback_layout.addWidget(self, 0)
        self.show()

    def append_row(self, row_num: int, part_no: str = "") -> None:
        """Append a scanned row block left-to-right and scroll horizontally to keep newest visible."""
        if row_num in self._chips:
            existing = self._chips[row_num]
            QTimer.singleShot(
                0,
                lambda w=existing: self._scroll_area.ensureWidgetVisible(w, xMargin=16, yMargin=0),
            )
            return

        chip = QLabel(f"Row {row_num} ✓", self._inner_widget)
        chip.setFixedHeight(22)
        chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip.setToolTip(f"UI Row {row_num}" + (f" • {part_no}" if part_no else ""))
        chip.setStyleSheet(
            """
            QLabel {
                background-color: #DCFCE7;
                color: #15803D;
                border: 1px solid #86EFAC;
                border-radius: 4px;
                font-weight: 700;
                font-size: 11px;
                padding: 1px 8px;
            }
            """
        )

        self._chips_layout.addWidget(chip)
        chip.show()
        self._chips[row_num] = chip

        def _sync_scroll() -> None:
            self._inner_widget.adjustSize()
            hbar = self._scroll_area.horizontalScrollBar()
            if hbar is not None:
                hbar.setValue(hbar.maximum())

        QTimer.singleShot(0, _sync_scroll)

    def clear_rows(self) -> None:
        """Clear all scanned row blocks."""
        for chip in self._chips.values():
            self._chips_layout.removeWidget(chip)
            chip.deleteLater()
        self._chips.clear()
        self._inner_widget.adjustSize()
