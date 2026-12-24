"""Calibration tab: build a size-exclusion calibration from a Blue Dextran run
and a standards run, see the fit live, save it, or load a saved one."""
from __future__ import annotations

import math
import os

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from fplc_analysis import ColumnCalibration, Standard, load_standards, void_volume

from .model import Workspace

# Standards offered in the list: the lab's table, standards/protein_standards.csv
# (MW, Stokes radius, s20,w, partial specific volume, sources). Usual standards
# first, then the rest, each group by MW. Any other name and MW can be typed.
try:
    _TABLE = load_standards()
except OSError:
    _TABLE = []
_TABLE.sort(key=lambda s: (not s.usual, -s.mw_da))
PRESETS = [(s.name, s.mw_kDa) for s in _TABLE] or [
    ("Thyroglobulin", 669.0), ("Apoferritin", 443.0), ("beta-Amylase", 200.0),
    ("yADH", 150.0), ("Conalbumin", 75.0), ("RNase A", 13.7)]
# "Auto-assign": the Dec 2026 Superose 6 six-protein mix, MW from the table
_AUTO_NAMES = ["Thyroglobulin", "Apoferritin", "beta-Amylase", "yADH", "Conalbumin", "RNase A"]
AUTO_KIT = [(n, dict(PRESETS)[n]) for n in _AUTO_NAMES if n in dict(PRESETS)]
NONE = "—"
COLS = ["Use", "Ve (ml)", "Standard", "MW (kDa)", "Kav", "Error %"]


class CalibrationTab(QWidget):
    calibration_changed = Signal()

    def __init__(self, ws: Workspace, settings_store, parent=None):
        super().__init__(parent)
        self.ws = ws
        self.store = settings_store            # QSettings, for the last folder
        self.rows: list[dict] = []             # {"Ve": float, "name": str, "mw": float, "use": bool}
        self._building = False

        self.name = QLineEdit("Superose 6 Increase 10/300 GL")
        self.v0_run = QComboBox()
        self.v0 = QDoubleSpinBox()
        self.v0.setRange(0.0, 500.0); self.v0.setDecimals(3); self.v0.setSuffix(" ml"); self.v0.setKeyboardTracking(False)
        self.vt = QDoubleSpinBox()
        self.vt.setRange(0.1, 1000.0); self.vt.setDecimals(2); self.vt.setValue(24.0); self.vt.setSuffix(" ml")
        self.vt.setKeyboardTracking(False)
        self.vt.setToolTip("Total volume: the column's bed volume, or a small-molecule (acetone) peak")
        self.std_run = QComboBox()
        auto = QPushButton("Auto-assign")
        auto.setToolTip("Assign the six-protein mix (thyroglobulin, apoferritin, beta-amylase, yADH, "
                        "conalbumin, RNase A) to the peaks before Vt, largest first")
        auto.clicked.connect(self.auto_assign)
        save = QPushButton("Save…")
        save.clicked.connect(self.save)
        load = QPushButton("Load…")
        load.clicked.connect(self.load_dialog)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.addRow("Column", self.name)
        form.addRow("Void run", self.v0_run)
        form.addRow("V0", self.v0)
        form.addRow("Vt", self.vt)
        form.addRow("Standards", self.std_run)
        btns = QHBoxLayout()
        for b in (auto, save, load):
            btns.addWidget(b)
        left = QVBoxLayout()
        left.addLayout(form)
        left.addLayout(btns)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        left.addWidget(self.info)
        left.addStretch(1)
        left_w = QWidget(); left_w.setLayout(left); left_w.setMaximumWidth(310)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        for c, wdt in ((0, 44), (1, 64), (3, 88), (4, 52), (5, 58)):
            self.table.setColumnWidth(c, wdt)

        self.fit_plot = pg.PlotWidget(background="k")
        self.fit_plot.setLabel("bottom", "Kav")
        self.fit_plot.setLabel("left", "log10 MW (Da)")
        self.fit_plot.setMinimumWidth(160)
        self.fit_plot.setMaximumWidth(190)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(left_w)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.fit_plot)

        for combo in (self.v0_run, self.std_run):      # long run names must not squeeze the labels
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
        self.name.setCursorPosition(0)

        self.v0_run.activated.connect(self._v0_run_chosen)
        self.std_run.activated.connect(lambda _: self.rebuild_rows(from_run=True))
        for w in (self.v0, self.vt):
            w.valueChanged.connect(lambda _=None: self.refit())
        self.name.editingFinished.connect(self.refit)

    # ---- run lists --------------------------------------------------------
    def refresh_runs(self) -> None:
        """Called when runs are added, removed or reprocessed."""
        names = [e.label for e in self.ws.runs]
        for combo in (self.v0_run, self.std_run):
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(NONE)
            combo.addItems(names)
            combo.setCurrentIndex(max(0, combo.findText(current)))
            combo.blockSignals(False)
        if self.std_run.currentIndex() > 0:
            self.rebuild_rows(from_run=True, keep=True)

    def _entry(self, combo):
        i = combo.currentIndex() - 1
        return self.ws.runs[i] if 0 <= i < len(self.ws.runs) else None

    def _v0_run_chosen(self, _=None):
        e = self._entry(self.v0_run)
        if e is None or e.result is None or e.result.peaks.empty:
            self.info.setText("No peak found in the void run.")
            return
        self.v0.setValue(void_volume(e.result.peaks))   # refits through valueChanged

    # ---- standards table --------------------------------------------------
    def rebuild_rows(self, from_run: bool, keep: bool = False) -> None:
        e = self._entry(self.std_run)
        if from_run and e is not None and e.result is not None:
            old = self.rows if keep else []
            self.rows = []
            for ve in e.result.peaks["Ve_ml"]:
                prev = min(old, key=lambda r: abs(r["Ve"] - ve), default=None)
                if prev is not None and abs(prev["Ve"] - ve) < 0.05:
                    self.rows.append(dict(prev, Ve=float(ve)))
                else:
                    self.rows.append({"Ve": float(ve), "name": NONE, "mw": float("nan"), "use": False})
        self._fill_table()
        self.refit()

    def _fill_table(self) -> None:
        self._building = True
        self.table.setRowCount(len(self.rows))
        for r, row in enumerate(self.rows):
            use = QCheckBox()
            use.setChecked(row["use"])
            use.toggled.connect(lambda on, r=r: self._edit(r, use=on))
            holder = QWidget(); hl = QHBoxLayout(holder); hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignCenter); hl.addWidget(use)
            self.table.setCellWidget(r, 0, holder)
            ve = QTableWidgetItem(f"{row['Ve']:.3f}")
            ve.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(r, 1, ve)
            combo = QComboBox()
            combo.setEditable(True)
            combo.addItem(NONE)
            combo.addItems([n for n, _ in PRESETS])
            combo.setCurrentText(row["name"])
            combo.lineEdit().setCursorPosition(0)        # show the start of long names
            combo.currentTextChanged.connect(lambda t, r=r: self._name_changed(r, t))
            self.table.setCellWidget(r, 2, combo)
            mw = QDoubleSpinBox()
            mw.setRange(0.0, 1e6); mw.setDecimals(1); mw.setKeyboardTracking(False)
            mw.setSpecialValueText(" ")
            mw.setValue(0.0 if math.isnan(row["mw"]) else row["mw"])
            mw.valueChanged.connect(lambda v, r=r: self._edit(r, mw=(v if v > 0 else float("nan"))))
            self.table.setCellWidget(r, 3, mw)
            for c in (4, 5):
                it = QTableWidgetItem("")
                it.setFlags(Qt.ItemIsEnabled)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, c, it)
        self._building = False

    def _name_changed(self, r, text):
        if self._building:
            return
        mw = dict(PRESETS).get(text)
        row = self.rows[r]
        row["name"] = text
        if text == NONE:
            row["use"] = False
        else:
            row["use"] = True
            if mw is not None:
                row["mw"] = mw
        # rebuild after this signal returns: the combo box that sent it is replaced
        QTimer.singleShot(0, self._fill_and_refit)

    def _fill_and_refit(self):
        self._fill_table()
        self.refit()

    def _edit(self, r, **kw):
        if self._building:
            return
        self.rows[r].update(kw)
        self.refit()

    def auto_assign(self) -> None:
        vt = self.vt.value()
        inside = [i for i, row in enumerate(self.rows) if row["Ve"] < vt]
        if len(inside) != len(AUTO_KIT):
            QMessageBox.information(self, "Auto-assign",
                                    f"{len(inside)} peaks lie before Vt, but the standard set has {len(AUTO_KIT)}.\n"
                                    "Change the peak settings, or pick each standard from the list.")
            return
        kit = sorted(AUTO_KIT, key=lambda s: -s[1])
        for row in self.rows:
            row.update(name=NONE, mw=float("nan"), use=False)
        for i, (name, mw) in zip(inside, kit):
            self.rows[i].update(name=name, mw=mw, use=True)
        self._fill_table()
        self.refit()

    # ---- fitting ----------------------------------------------------------
    def current_calibration(self) -> ColumnCalibration | None:
        used = [r for r in self.rows if r["use"] and r["name"] != NONE and not math.isnan(r["mw"]) and r["mw"] > 0]
        if self.vt.value() <= self.v0.value():
            return None
        cal = ColumnCalibration(column=self.name.text().strip() or "column", V0_ml=self.v0.value(),
                                Vt_ml=self.vt.value(),
                                standards=[Standard(r["name"], float(r["mw"]), float(r["Ve"])) for r in used])
        void = self._entry(self.v0_run)
        std = self._entry(self.std_run)
        parts = []
        if void is not None:
            parts.append(f"V0 from run {void.label}")
        if std is not None:
            parts.append(f"standards from run {std.label}")
        cal.notes = "; ".join(parts)
        if len(used) >= 2:
            cal.fit()
        return cal

    def refit(self) -> None:
        if self._building:
            return
        cal = self.current_calibration()
        self.fit_plot.clear()
        if cal is None or cal.slope is None:
            self.info.setText("Assign at least two standards to fit." if cal is not None else "Vt must be larger than V0.")
            for r in range(self.table.rowCount()):
                for c in (4, 5):
                    self.table.item(r, c).setText("")
            # an unfitted V0/Vt is still useful on the plot (Kav axis, V0/Vt lines)
            self.ws.calibration = cal if (cal is not None and cal.V0_ml > 0) else None
            self.ws.calibration_path = ""
            self.calibration_changed.emit()
            return
        for r, row in enumerate(self.rows):
            k = float(cal.kav(row["Ve"]))
            self.table.item(r, 4).setText(f"{k:.3f}")
            err = ""
            if row["use"] and not math.isnan(row["mw"]):
                err = f"{(float(cal.mw_kDa(row['Ve'])) / row['mw'] - 1) * 100:+.0f}"
            self.table.item(r, 5).setText(err)
        k = cal.kav([s.Ve_ml for s in cal.standards])
        y = np.log10(np.array([s.mw_kDa for s in cal.standards]) * 1000)
        self.fit_plot.plot(k, y, pen=None, symbol="o", symbolSize=8, symbolBrush="#00FFFF")
        kk = np.linspace(min(k.min(), 0.0), max(k.max(), 1.0), 20)
        self.fit_plot.plot(kk, cal.intercept + cal.slope * kk, pen=pg.mkPen("#9A9A9A", width=1))
        self.info.setText(f"log MW = {cal.intercept:.3f} {cal.slope:+.3f}·Kav\n"
                          f"R² = {cal.r_squared:.3f}, {len(cal.standards)} standards")
        self.ws.calibration = cal
        self.ws.calibration_path = ""
        self.calibration_changed.emit()

    # ---- files ------------------------------------------------------------
    def _default_dir(self) -> str:
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "columns")
        return str(self.store.value("calibration_dir", here))

    def save(self) -> None:
        cal = self.ws.calibration
        if cal is None or cal.slope is None:
            QMessageBox.information(self, "Save calibration", "There is no fitted calibration to save yet.")
            return
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in cal.column)
        path, _ = QFileDialog.getSaveFileName(self, "Save calibration",
                                              os.path.join(self._default_dir(), f"{safe}_{cal.created}.json"),
                                              "Calibration (*.json)")
        if path:
            self.save_to(path)

    def save_to(self, path: str) -> None:
        self.ws.calibration.save(path)
        self.ws.calibration_path = path
        self.store.setValue("calibration_dir", os.path.dirname(path))
        self.store.setValue("calibration_file", path)
        self.info.setText(self.info.text() + f"\nSaved: {os.path.basename(path)}")

    def load_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load calibration", self._default_dir(), "Calibration (*.json)")
        if path:
            self.load(path)

    def load(self, path: str) -> None:
        try:
            cal = ColumnCalibration.load(path)
            if cal.slope is None and len(cal.standards) >= 2:
                cal.fit()
        except Exception as e:
            QMessageBox.warning(self, "Load calibration", f"Could not read {path}:\n{e}")
            return
        self._building = True
        self.name.setText(cal.column)
        self.v0.setValue(cal.V0_ml)
        self.vt.setValue(cal.Vt_ml)
        self.v0_run.setCurrentIndex(0)
        self.std_run.setCurrentIndex(0)
        self.rows = [{"Ve": s.Ve_ml, "name": s.name, "mw": s.mw_kDa, "use": True} for s in cal.standards]
        self._building = False
        self._fill_table()
        self.refit()
        self.ws.calibration_path = path
        self.store.setValue("calibration_dir", os.path.dirname(path))
        self.store.setValue("calibration_file", path)
        self.info.setText(self.info.text() + f"\nLoaded: {os.path.basename(path)}")
