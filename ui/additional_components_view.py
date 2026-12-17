from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class _ComponentDetailsDialog(QDialog):
    def __init__(self, item: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Component Details — {item.get('part_no') or 'Unknown Part'}")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.addRow("Part Number:", QLabel(str(item.get("part_no") or "—")))
        form.addRow("Description:", QLabel(str(item.get("description") or "—")))
        form.addRow("Quantity:", QLabel(str(item.get("qty") or 1)))
        form.addRow("Supplier:", QLabel(str(item.get("supplier") or "Unknown")))
        form.addRow("Status:", QLabel(str(item.get("status") or "Needs Review")))
        form.addRow("Scanned At:", QLabel(str(item.get("scanned_at") or "—")))
        layout.addLayout(form)

        entries: list[tuple[str, str]] = item.get("entries") or []
        if entries:
            layout.addWidget(QLabel("Extracted Label Fields:"))
            details_box = QTextEdit()
            details_box.setReadOnly(True)
            details_box.setMaximumHeight(180)
            details_box.setPlainText("\n".join(f"{k}: {v}" for k, v in entries))
            layout.addWidget(details_box)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class _EditComponentDialog(QDialog):
    def __init__(self, item: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Additional Component")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.part_edit = QLineEdit(str(item.get("part_no") or ""))
        self.desc_edit = QLineEdit(str(item.get("description") or ""))
        self.supplier_edit = QLineEdit(str(item.get("supplier") or "Unknown"))
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(0, 10_000_000)
        try:
            self.qty_spin.setValue(int(float(item.get("qty") or 1)))
        except (TypeError, ValueError):
            self.qty_spin.setValue(1)

        form.addRow("Part Number:", self.part_edit)
        form.addRow("Description:", self.desc_edit)
        form.addRow("Supplier:", self.supplier_edit)
        form.addRow("Quantity:", self.qty_spin)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def updated_values(self) -> dict[str, Any]:
        return {
            "part_no": self.part_edit.text().strip() or "Unlabeled Part",
            "description": self.desc_edit.text().strip() or "Scanned component not listed in BOM",
            "supplier": self.supplier_edit.text().strip() or "Unknown",
            "qty": int(self.qty_spin.value()),
        }


class _ClickableThumbLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class _ImageZoomOverlay(QWidget):
    """Full-window zoomed image preview; clicking anywhere dismisses it."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._source_pixmap: QPixmap | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background-color: rgba(15, 23, 42, 220);")
        self.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._img_label = QLabel()
        self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_label.setStyleSheet(
            "background-color: #FFFFFF; border-radius: 10px; padding: 10px;"
        )
        layout.addWidget(self._img_label)

        hint = QLabel("Click anywhere to return")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(
            "color: #E2E8F0; font-size: 12px; font-weight: 600; "
            "margin-top: 8px; background: transparent;"
        )
        layout.addWidget(hint)

    def open_pixmap(self, pixmap: QPixmap) -> None:
        if pixmap.isNull():
            return
        top_win = self.window()
        if top_win is not None and self.parentWidget() is not top_win:
            self.setParent(top_win)
        self._source_pixmap = pixmap
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self._rescale()
        self.raise_()
        self.show()

    def _rescale(self) -> None:
        if not self._source_pixmap or self._source_pixmap.isNull():
            return
        max_w = max(240, int(self.width() * 0.82))
        max_h = max(180, int(self.height() * 0.80))
        self._img_label.setPixmap(
            self._source_pixmap.scaled(
                max_w,
                max_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.isVisible():
            self._rescale()

    def mousePressEvent(self, event) -> None:
        self.hide()
        event.accept()


class AdditionalComponentsPanel(QWidget):
    """Displays scanned items not found in the active BOM as cards with summary metrics."""

    count_changed = Signal(int)

    def __init__(
        self,
        on_confirm_cb: Callable[[dict[str, Any]], None] | None = None,
        on_edit_cb: Callable[[dict[str, Any]], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items: list[dict[str, Any]] = []
        self._on_confirm_cb = on_confirm_cb
        self._on_edit_cb = on_edit_cb
        self._zoom_overlay = _ImageZoomOverlay(self.window() or self)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 8, 0, 0)
        root.setSpacing(12)

        header_bar = QHBoxLayout()
        title_box = QVBoxLayout()
        title_lbl = QLabel("Additional Components")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #0F172A;")
        sub_lbl = QLabel("Scanned components not found in the uploaded BOM.")
        sub_lbl.setStyleSheet("font-size: 12px; color: #64748B;")
        title_box.addWidget(title_lbl)
        title_box.addWidget(sub_lbl)
        header_bar.addLayout(title_box)
        header_bar.addStretch()

        self.stat_total_items = self._make_stat_pill("Total Items", "0")
        self.stat_total_qty = self._make_stat_pill("Total Quantity", "0")
        self.stat_needs_review = self._make_stat_pill("Needs Review", "0")
        self.stat_confirmed = self._make_stat_pill("Confirmed", "0")

        for pill in (
            self.stat_total_items,
            self.stat_total_qty,
            self.stat_needs_review,
            self.stat_confirmed,
        ):
            header_bar.addWidget(pill)

        root.addLayout(header_bar)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        self.grid_host = QWidget()
        self.grid_layout = QGridLayout(self.grid_host)
        self.grid_layout.setContentsMargins(2, 2, 2, 2)
        self.grid_layout.setSpacing(12)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        self.scroll_area.setWidget(self.grid_host)
        root.addWidget(self.scroll_area, stretch=1)

        self.empty_label = QLabel(
            "No additional components scanned yet. Unmatched items will appear here."
        )
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setStyleSheet("color: #64748B; padding: 28px; font-size: 13px;")
        root.addWidget(self.empty_label)

        self._refresh_view()

    @staticmethod
    def _make_stat_pill(label_text: str, value_text: str) -> QFrame:
        frame = QFrame()
        frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 6px 10px; }"
        )
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(6, 2, 6, 2)
        lay.setSpacing(6)
        val_lbl = QLabel(value_text)
        val_lbl.setObjectName("val")
        val_lbl.setStyleSheet("font-weight: 700; font-size: 13px; color: #0F172A;")
        lbl = QLabel(label_text)
        lbl.setStyleSheet("font-size: 12px; color: #64748B;")
        lay.addWidget(val_lbl)
        lay.addWidget(lbl)
        return frame

    @staticmethod
    def _set_pill_value(pill: QFrame, text: str) -> None:
        val_lbl = pill.findChild(QLabel, "val")
        if val_lbl is not None:
            val_lbl.setText(text)

    def clear_items(self) -> None:
        self._items.clear()
        self._refresh_view()
        self.count_changed.emit(0)

    def set_items(self, items: list[dict[str, Any]]) -> None:
        self._items = list(items)
        self._refresh_view()
        self.count_changed.emit(len(self._items))

    def add_item(self, item: dict[str, Any]) -> None:
        record = dict(item)
        record.setdefault("status", "Needs Review")
        record.setdefault("scanned_at", datetime.now().strftime("%d-%m-%Y %H:%M"))
        self._items.append(record)
        self._refresh_view()
        self.count_changed.emit(len(self._items))

    def items(self) -> list[dict[str, Any]]:
        return list(self._items)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if (
            hasattr(self, "_zoom_overlay")
            and self._zoom_overlay.isVisible()
            and self._zoom_overlay.parentWidget()
        ):
            self._zoom_overlay.setGeometry(self._zoom_overlay.parentWidget().rect())

    def _refresh_view(self) -> None:
        total_items = len(self._items)
        total_qty = 0
        needs_review = 0
        confirmed = 0

        for it in self._items:
            try:
                total_qty += int(float(it.get("qty") or 0))
            except (TypeError, ValueError):
                pass
            if str(it.get("status") or "").lower() == "confirmed":
                confirmed += 1
            else:
                needs_review += 1

        self._set_pill_value(self.stat_total_items, str(total_items))
        self._set_pill_value(self.stat_total_qty, f"{total_qty:,}")
        self._set_pill_value(self.stat_needs_review, str(needs_review))
        self._set_pill_value(self.stat_confirmed, str(confirmed))

        while self.grid_layout.count():
            child = self.grid_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()

        has_items = total_items > 0
        self.scroll_area.setVisible(has_items)
        self.empty_label.setVisible(not has_items)

        cols_per_row = 3
        for idx, item in enumerate(self._items):
            r = idx // cols_per_row
            c = idx % cols_per_row
            card = self._build_card(item)
            self.grid_layout.addWidget(card, r, c)

    def _build_card(self, item: dict[str, Any]) -> QFrame:
        card = QFrame()
        card.setMinimumHeight(175)
        card.setStyleSheet(
            "QFrame { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; }"
        )
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(12, 12, 12, 12)
        card_lay.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        thumb = _ClickableThumbLabel()
        thumb.setFixedSize(160, 115)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setStyleSheet(
            "background: #F1F5F9; border: 1px solid #CBD5E1; border-radius: 8px; "
            "color: #94A3B8; font-size: 11px;"
        )

        img_path = item.get("image_path")
        if img_path and Path(img_path).exists():
            pm = QPixmap(str(img_path))
            if not pm.isNull():
                thumb.setPixmap(
                    pm.scaled(
                        152,
                        107,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                thumb.setCursor(Qt.CursorShape.PointingHandCursor)
                thumb.setToolTip("Click to zoom in")
                thumb.clicked.connect(lambda pix=pm: self._zoom_overlay.open_pixmap(pix))
            else:
                thumb.setText("No Img")
        else:
            thumb.setText("No Img")

        top_row.addWidget(thumb)

        info_col = QVBoxLayout()
        info_col.setSpacing(2)

        title_row = QHBoxLayout()
        part_lbl = QLabel(str(item.get("part_no") or "Unlabeled Part"))
        part_lbl.setStyleSheet("font-weight: 700; font-size: 13px; color: #0F172A; border: none;")
        title_row.addWidget(part_lbl)
        title_row.addStretch()

        is_confirmed = str(item.get("status") or "").lower() == "confirmed"
        badge = QLabel("Confirmed" if is_confirmed else "Needs Review")
        badge.setStyleSheet(
            "font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 10px; border: none; "
            + (
                "background: #DCFCE7; color: #166534;"
                if is_confirmed
                else "background: #FEF3C7; color: #92400E;"
            )
        )
        title_row.addWidget(badge)
        info_col.addLayout(title_row)

        desc_lbl = QLabel(str(item.get("description") or "Scanned component not in BOM"))
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet("font-size: 12px; color: #334155; border: none;")
        info_col.addWidget(desc_lbl)

        meta_lbl = QLabel(
            f"Quantity: {item.get('qty') or 1} | Supplier: {item.get('supplier') or 'Unknown'}"
        )
        meta_lbl.setStyleSheet("font-size: 11px; color: #64748B; border: none;")
        info_col.addWidget(meta_lbl)

        time_lbl = QLabel(f"Scanned: {item.get('scanned_at') or '—'}")
        time_lbl.setStyleSheet("font-size: 11px; color: #94A3B8; border: none;")
        info_col.addWidget(time_lbl)

        top_row.addLayout(info_col, stretch=1)
        card_lay.addLayout(top_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        view_btn = QPushButton("View Details")
        view_btn.clicked.connect(lambda _=False, it=item: self._on_view_details(it))

        edit_btn = QPushButton("Edit")
        edit_btn.clicked.connect(lambda _=False, it=item: self._on_edit_item(it))

        confirm_btn = QPushButton("✓ Confirm")
        confirm_btn.setEnabled(not is_confirmed)
        confirm_btn.clicked.connect(lambda _=False, it=item: self._on_confirm_item(it))

        btn_row.addWidget(view_btn)
        btn_row.addWidget(edit_btn)
        btn_row.addWidget(confirm_btn)
        card_lay.addLayout(btn_row)

        return card

    def _on_view_details(self, item: dict[str, Any]) -> None:
        dlg = _ComponentDetailsDialog(item, parent=self)
        dlg.exec()

    def _on_edit_item(self, item: dict[str, Any]) -> None:
        dlg = _EditComponentDialog(item, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            item.update(dlg.updated_values())
            self._refresh_view()
            if self._on_edit_cb is not None:
                self._on_edit_cb(item)

    def _on_confirm_item(self, item: dict[str, Any]) -> None:
        item["status"] = "Confirmed"
        self._refresh_view()
        if self._on_confirm_cb is not None:
            self._on_confirm_cb(item)