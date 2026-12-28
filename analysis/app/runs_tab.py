"""Runs tab: the loaded runs, which are shown, which is active, colours."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QColorDialog, QComboBox, QHBoxLayout,
                               QHeaderView, QPushButton, QRadioButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget, QCheckBox)

from .model import Workspace

COLS = ["Show", "Active", "Scale", "Calibration role", "Colour", "Run", "Column", "Notes"]
ROLE_LABELS = [("", "—"), ("void", "Void (Blue Dextran)"), ("standards", "Standards")]


def _centred(widget: QWidget) -> QWidget:
    holder = QWidget()
    lay = QHBoxLayout(holder)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setAlignment(Qt.AlignCenter)
    lay.addWidget(widget)
    return holder


class RunsTab(QWidget):
    add_requested = Signal()
    remove_requested = Signal(int)
    clear_requested = Signal()
    changed = Signal()            # show / scale / colour / active changed
    role_changed = Signal()       # a run's calibration role changed

    def __init__(self, ws: Workspace, parent=None):
        super().__init__(parent)
        self.ws = ws
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setDefaultSectionSize(36)
        hh = self.table.horizontalHeader()
        for c in range(5):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.Stretch)
        hh.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(7, QHeaderView.Stretch)
        self.active_group = QButtonGroup(self)
        self.active_group.setExclusive(True)
        self.active_group.idClicked.connect(self._set_active)

        add = QPushButton("Add runs…")
        add.clicked.connect(self.add_requested)
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove)
        clear = QPushButton("Clear all")
        clear.clicked.connect(self.clear_requested)
        buttons = QVBoxLayout()
        for b in (add, remove, clear):
            buttons.addWidget(b)
        buttons.addStretch(1)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.table, 1)
        lay.addLayout(buttons)

    def refresh(self) -> None:
        for b in self.active_group.buttons():
            self.active_group.removeButton(b)
        self.table.setRowCount(len(self.ws.runs))
        for r, e in enumerate(self.ws.runs):
            show = QCheckBox()
            show.setChecked(e.visible)
            show.toggled.connect(lambda on, e=e: self._toggle(e, "visible", on))
            self.table.setCellWidget(r, 0, _centred(show))
            act = QRadioButton()
            act.setChecked(r == self.ws.active)
            self.active_group.addButton(act, r)
            self.table.setCellWidget(r, 1, _centred(act))
            scale = QCheckBox()
            scale.setChecked(e.scale_to_max)
            scale.toggled.connect(lambda on, e=e: self._toggle(e, "scale_to_max", on))
            self.table.setCellWidget(r, 2, _centred(scale))
            role = QComboBox()
            for _, text in ROLE_LABELS:
                role.addItem(text)
            role.setCurrentIndex([k for k, _ in ROLE_LABELS].index(e.role) if e.role in [k for k, _ in ROLE_LABELS] else 0)
            role.setToolTip("Void: Blue Dextran run that sets V0 for standards run on the same day.\n"
                            "Standards: run whose peaks are assigned to standards in the Calibration tab.")
            role.currentIndexChanged.connect(lambda i, e=e: self._set_role(e, ROLE_LABELS[i][0]))
            self.table.setCellWidget(r, 3, role)
            col = QPushButton()
            col.setFixedSize(44, 28)
            col.setStyleSheet(f"background-color: {e.colour}; border: 1px solid #888; min-height: 0px;")
            col.clicked.connect(lambda _=False, e=e, b=col: self._pick_colour(e, b))
            self.table.setCellWidget(r, 4, _centred(col))
            name = QTableWidgetItem(e.label)
            name.setToolTip(e.run.path)
            self.table.setItem(r, 5, name)
            self.table.setItem(r, 6, QTableWidgetItem(str(e.run.metadata.get("Column_type", ""))))
            note = e.error or e.run.notes.get("Sample", "") or e.run.notes.get("Other_Notes", "")
            note = " ".join(str(note).split())[:120]
            if not e.error and e.run.injection_ml:
                # volumes are shown from injection; say where it was in the run
                note = f"{note} · injected at {e.run.injection_ml:g} ml of the run".strip(" ·")
            item = QTableWidgetItem(note)
            if not e.error and e.run.injection_ml:
                item.setToolTip("The method pumped this much before switching the valve to INJECT. "
                                "All volumes here (plot, peaks, tubes) are counted from the injection, "
                                "as in the calibration runs.")
            if e.error:
                item.setForeground(QColor("#FF6B6B"))
            self.table.setItem(r, 7, item)

    def _toggle(self, e, attr, on):
        setattr(e, attr, on)
        self.changed.emit()

    def _set_role(self, e, role):
        e.role = role
        self.role_changed.emit()

    def _set_active(self, row: int):
        if row != self.ws.active:
            self.ws.active = row
            self.changed.emit()

    def _pick_colour(self, e, button):
        c = QColorDialog.getColor(QColor(e.colour), self, "Run colour")
        if c.isValid():
            e.colour = c.name()
            button.setStyleSheet(f"background-color: {e.colour}; border: 1px solid #888; min-height: 0px;")
            self.changed.emit()

    def _remove(self):
        row = self.table.currentRow()
        if row < 0 and self.ws.runs:
            row = self.ws.active
        if row >= 0:
            self.remove_requested.emit(row)
