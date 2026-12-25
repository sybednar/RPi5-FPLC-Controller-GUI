"""Peaks tab: peak-finding settings (in ml and AU) and the active run's peak table."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from fplc_analysis import Settings

COLS = [("#", "peak", "{:.0f}"), ("Ve\n(ml)", "Ve_ml", "{:.3f}"), ("Kav", "Kav", "{:.3f}"),
        ("MW\n(kDa)", "MW_kDa", "{:.1f}"), ("Rs\n(nm)", "Rs_nm", "{:.2f}"),
        ("S\n(type)", "S", "{:.2f}"), ("M S-M\n(kDa)", "M_SM_kDa", "{:.0f}"), ("f/fmin", "f_fmin", "{:.2f}"),
        ("Height\n(AU)", "height_AU", "{:.4f}"), ("Width\n(ml)", "fwhm_ml", "{:.2f}"),
        ("Area\n(AU·ml)", "area_AU_ml", "{:.4f}"), ("µg", "ug", "{:.1f}"),
        ("Frac.", "fraction", "{:.0f}"), ("Note", "note", "{}")]
S_COL = 5
TIPS = {"Rs_nm": "Stokes radius from the calibration's Rs fit",
        "S": "Tap and type the peak's sedimentation coefficient (s20,w) from your gradient",
        "M_SM_kDa": "Native mass from Rs and S (Siegel & Monty 1966), water at 20 °C, v-bar 0.73",
        "f_fmin": "Rs / Rmin: about 1.2 globular, 1.5-1.9 moderately elongated, 2-3 highly elongated",
        "ug": "Protein in the peak (area above its drop line), when E is set in the Fractions tab",
        "fraction": "Tube the peak top went into (corrected for the delay volume)"}


def _spin(lo, hi, step, decimals, value, suffix=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setDecimals(decimals)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


class PeaksTab(QWidget):
    settings_changed = Signal()
    peak_selected = Signal(int)   # row, or -1
    s_edited = Signal(float, object)   # (Ve of the peak, S value or None)

    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.smooth = _spin(0.0, 1.0, 0.01, 3, settings.smooth_ml, " ml")
        self.smooth.setToolTip("Savitzky-Golay smoothing window; 0 = no smoothing")
        self.prom = _spin(0.0001, 1.0, 0.001, 4, settings.min_prominence, " AU")
        self.prom.setToolTip("How far a peak must rise above the dips on either side")
        self.spacing = _spin(0.01, 5.0, 0.05, 2, settings.min_distance_ml, " ml")
        self.spacing.setToolTip("Minimum distance between two peak tops")
        self.baseline = QCheckBox("AsLS")
        self.baseline.setChecked(settings.baseline == "asls")
        self.lam = _spin(2.0, 14.0, 0.5, 1, math.log10(settings.asls_lam))
        self.lam.setPrefix("λ 10^")
        self.lam.setToolTip("AsLS smoothness: larger = stiffer baseline")
        self.p = _spin(0.001, 0.5, 0.005, 3, settings.asls_p)
        self.p.setPrefix("p ")
        self.p.setToolTip("AsLS asymmetry: smaller = baseline hugs the bottom of the trace")

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.addRow("Smoothing", self.smooth)
        form.addRow("Min prominence", self.prom)
        form.addRow("Min spacing", self.spacing)
        base_row = QHBoxLayout()
        base_row.addWidget(self.baseline)
        base_row.addWidget(self.lam, 1)
        base_row.addWidget(self.p, 1)
        form.addRow("Baseline", base_row)
        left = QVBoxLayout()
        left.addLayout(form)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #BBBBBB;")
        left.addWidget(self.status)
        left.addStretch(1)
        left_w = QWidget()
        left_w.setLayout(left)
        left_w.setMaximumWidth(400)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels([c[0] for c in COLS])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked
                                   | QAbstractItemView.EditKeyPressed)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        for c, (_, key, _) in enumerate(COLS):
            if key in TIPS:
                self.table.horizontalHeaderItem(c).setToolTip(TIPS[key])
        self.table.itemChanged.connect(self._item_changed)
        self._ve: list[float] = []
        self.table.itemSelectionChanged.connect(
            lambda: self.peak_selected.emit(self.table.currentRow() if self.table.selectedItems() else -1))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(left_w)
        lay.addWidget(self.table, 1)

        # wait 0.3 s after the last change before reprocessing
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.settings_changed)
        for w in (self.smooth, self.prom, self.spacing, self.lam, self.p):
            w.valueChanged.connect(lambda _=None: self._timer.start())
        self.baseline.toggled.connect(self._baseline_toggled)
        self._baseline_toggled(self.baseline.isChecked(), start=False)

    def _baseline_toggled(self, on, start=True):
        self.lam.setEnabled(on)
        self.p.setEnabled(on)
        if start:
            self._timer.start()

    def read_settings(self, s: Settings) -> Settings:
        s.smooth_ml = self.smooth.value()
        s.min_prominence = self.prom.value()
        s.min_distance_ml = self.spacing.value()
        s.baseline = "asls" if self.baseline.isChecked() else None
        s.asls_lam = 10 ** self.lam.value()
        s.asls_p = self.p.value()
        return s

    def show_peaks(self, rows: list[dict], status: str = "") -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        self._ve = [float(r["Ve_ml"]) for r in rows]
        for r, row in enumerate(rows):
            for c, (_, key, fmt) in enumerate(COLS):
                v = row.get(key)
                text = "" if v is None or (isinstance(v, float) and math.isnan(v)) or v == "" else fmt.format(v)
                item = QTableWidgetItem(text)
                item.setTextAlignment((Qt.AlignLeft if key == "note" else Qt.AlignRight) | Qt.AlignVCenter)
                if c == S_COL:
                    item.setBackground(QColor("#2E3B4A"))
                    item.setToolTip(TIPS["S"])
                else:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if key == "note" and v:
                    item.setForeground(QColor("#FFB347"))
                if key in ("MW_kDa", "Rs_nm") and row.get("in_range") is False:
                    item.setText("—")
                    item.setToolTip("Outside the range of the standards: not extrapolated")
                self.table.setItem(r, c, item)
        self.table.clearSelection()
        self.table.blockSignals(False)
        self.status.setText(status)

    def _item_changed(self, item):
        if item.column() != S_COL or item.row() >= len(self._ve):
            return
        text = item.text().strip().replace(",", ".")
        try:
            value = float(text) if text else None
        except ValueError:
            value = None
        if value is not None and not (0.1 <= value <= 200):
            value = None
        self.s_edited.emit(self._ve[item.row()], value)
