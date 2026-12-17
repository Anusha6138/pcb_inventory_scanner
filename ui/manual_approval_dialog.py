from __future__ import annotations

from typing import Any

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, Slot
from PySide6.QtWidgets import QInputDialog, QWidget


class ManualApprovalBridge(QObject):
    """Thread-safe bridge allowing worker threads to prompt for manual approval on the GUI thread."""

    def __init__(self, parent_widget: QWidget) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget

    def request_approval(
        self, options: list[dict[str, Any]], candidates: list[str]
    ) -> dict[str, Any] | None:
        holder: dict[str, Any] = {"chosen": None}
        QMetaObject.invokeMethod(
            self,
            "_show_dialog",
            Qt.ConnectionType.BlockingQueuedConnection,
            Q_ARG(object, options),
            Q_ARG(object, candidates),
            Q_ARG(object, holder),
        )
        return holder["chosen"]

    @Slot(object, object, object)
    def _show_dialog(
        self,
        options: list[dict[str, Any]],
        candidates: list[str],
        holder: dict[str, Any],
    ) -> None:
        labels = [
            f"Row {opt['row_idx']}: {opt['matched_value']} "
            f"(conf {opt['score']:.2f}) — {opt.get('reason', '')}"
            for opt in options
        ]
        labels.append("None / Skip (Log to Not in BOM)")

        prompt_text = "Ambiguous or uncertain BOM match found."
        if candidates:
            prompt_text += f"\nExtracted: {', '.join(candidates[:5])}"
        prompt_text += "\nSelect a BOM row to approve:"

        selected_label, ok = QInputDialog.getItem(
            self._parent_widget,
            "Manual Match Approval",
            prompt_text,
            labels,
            0,
            False,
        )
        if ok and selected_label:
            try:
                idx = labels.index(selected_label)
                if idx < len(options):
                    holder["chosen"] = options[idx]
            except ValueError:
                holder["chosen"] = None