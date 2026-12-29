"""Peaks tab: peak-finding settings (in ml and AU) and the active run's peak table."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QAbstractItemView, QCheckBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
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
    zero_changed = Signal(str, object, float)   # 0.3 - (mode, step or None, manual ml)
    steps_changed = Signal(object)              # 0.3 - tuple of step numbers, or None for all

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

        # 0.3 - what the volumes count from, and which method steps are searched for peaks
        self.zero = QComboBox()
        self.zero.setToolTip("What 0 ml is, for this run: the injection (gel filtration), the start of\n"
                             "a step (e.g. the gradient of an ion exchange run), the start of the run,\n"
                             "or 'Manual' when injection and elution were saved as separate runs")
        self.manual = _spin(0.0, 500.0, 0.5, 2, 0.0, " ml")
        self.manual.setToolTip("Manual: this run started this many ml after the injection")
        zero_row = QHBoxLayout()
        zero_row.addWidget(self.zero, 3)
        zero_row.addWidget(self.manual, 2)
        form.addRow("Volume from", zero_row)
        self.steps = QComboBox()
        self.steps.setToolTip("Method steps whose peaks are listed (all steps are drawn)")
        form.addRow("Peaks in", self.steps)
        self._loading_run = False
        self.zero.currentIndexChanged.connect(self._zero_edited)
        self.manual.valueChanged.connect(lambda _=None: self._zero_edited())
        self.steps.currentIndexChanged.connect(self._steps_edited)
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

    # ---- 0.3: zero point and steps of the active run ----------------------------
    def show_run(self, entry) -> None:
        """Fill the two selectors for the active run (entry None: none open)."""
        self._loading_run = True
        self.zero.clear()
        self.steps.clear()
        if entry is None:
            for w in (self.zero, self.steps, self.manual):
                w.setEnabled(False)
            self._loading_run = False
            return
        run = entry.run
        from fplc_analysis import step_name
        inject = next((st for st in run.steps if st["valve"] == "INJECT"), None)
        self.zero.addItem("Injection" if inject else "Injection (= run start)", ("injection", None))
        self.zero.addItem("Start of run", ("run", None))
        for st in run.steps:
            self.zero.addItem(f"Step {st['step']}: {step_name(st)}", ("step", st["step"]))
        self.zero.addItem("Manual (ml after injection)", ("manual", None))
        for i in range(self.zero.count()):
            mode, step = self.zero.itemData(i)
            if mode == run.zero_mode and (mode != "step" or step == run.zero_step):
                self.zero.setCurrentIndex(i)
        self.manual.setValue(entry.manual_ml)
        self.manual.setEnabled(run.zero_mode == "manual")
        self.zero.setEnabled(True)

        rec = [st for st in run.steps if st["recorded"]]
        self.steps.addItem("All recorded steps", None)
        if inject is not None:
            later = tuple(st["step"] for st in rec if st["step"] >= inject["step"])
            if len(later) > 1 and len(later) < len(rec):
                self.steps.addItem(f"From the injection (step {later[0]}"
                                   + (f"–{later[-1]})" if len(later) > 1 else ")"), later)
        for st in rec:
            self.steps.addItem(f"Step {st['step']}: {step_name(st)}", (st["step"],))
        for i in range(self.steps.count()):
            if self.steps.itemData(i) == entry.peak_steps:
                self.steps.setCurrentIndex(i)
                break
        self.steps.setEnabled(len(rec) > 1)
        self._loading_run = False

    def _zero_edited(self, _=None):
        if self._loading_run or self.zero.currentIndex() < 0:
            return
        mode, step = self.zero.currentData()
        self.manual.setEnabled(mode == "manual")
        self.zero_changed.emit(mode, step, self.manual.value())

    def _steps_edited(self, _=None):
        if self._loading_run or self.steps.currentIndex() < 0:
            return
        self.steps_changed.emit(self.steps.currentData())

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
