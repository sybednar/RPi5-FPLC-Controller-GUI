"""Calibration tab: build a size-exclusion calibration from Blue Dextran (void)
runs and one or more standards runs, see the fit live, save it, or load one.

Which runs are void and which are standards is set in the Runs tab (column
"Calibration role"). Each standards run uses the V0 of the void run from the
same day; with no same-day void run, the mean V0 of all void runs.
"""
from __future__ import annotations

import glob
import math
import os

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QFrame, QScrollArea, QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from fplc_analysis import ColumnCalibration, Standard, load_standards, run_date, void_volume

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
RS = {s.name: s.rs_nm for s in _TABLE if math.isfinite(s.rs_nm)}
# "Auto-assign": the six-protein mix, MW from the table
_AUTO_NAMES = ["Thyroglobulin", "Apoferritin", "beta-Amylase", "yADH", "Conalbumin", "RNase A"]
AUTO_KIT = [(n, dict(PRESETS)[n]) for n in _AUTO_NAMES if n in dict(PRESETS)]
NONE = "—"
COLS = ["Use", "Run", "Ve\n(ml)", "Standard", "MW\n(kDa)", "Rs\n(nm)", "Kav", "Err\n%"]
FIT_LABELS = [("linear", "Straight line"), ("quadratic", "2nd order")]
RS_LABELS = [(None, "No Rs fit"), ("linear", "Rs: linear"), ("ackers", "Rs: Ackers")]


def _short(run_label: str) -> str:
    """'2026_Dec_22_121334_CalbII' -> 'Dec22 CalbII'."""
    p = run_label.split("_")
    return f"{p[1]}{p[2]} {'_'.join(p[4:])}".strip() if len(p) >= 4 else run_label


def find_run_file(label: str, folders) -> str | None:
    """0.3.1 - where a run named in a calibration file is now: FPLC_GUI saves
    <folder>/<run>/<run>.csv; also looked for one level deeper, or loose in a folder."""
    for top in folders:
        if not top or not os.path.isdir(top):
            continue
        for cand in (os.path.join(top, label, label + ".csv"), os.path.join(top, label + ".csv")):
            if os.path.isfile(cand):
                return cand
        hits = sorted(glob.glob(os.path.join(top, "*", label, label + ".csv"))
                      + glob.glob(os.path.join(top, "*", label + ".csv")))
        if hits:
            return hits[0]
    return None


class CalibrationTab(QWidget):
    calibration_changed = Signal()
    open_runs_requested = Signal(list)     # 0.3.1 - paths of the runs a loaded calibration came from

    def __init__(self, ws: Workspace, settings_store, parent=None):
        super().__init__(parent)
        self.ws = ws
        self.store = settings_store            # QSettings, for the last folder
        self.rows: list[dict] = []             # {"run", "V0", "Ve", "name", "mw", "use"}
        self.source = "runs"                   # rows from the runs ("runs") or a loaded file ("file")
        self._building = False

        self.name = QLineEdit("Superose 6 Increase 10/300 GL")
        self.name.setCursorPosition(0)
        self.vt = QDoubleSpinBox()
        self.vt.setRange(0.1, 1000.0); self.vt.setDecimals(2); self.vt.setValue(24.0); self.vt.setSuffix(" ml")
        self.vt.setKeyboardTracking(False)
        self.vt.setToolTip("Total volume: the column's bed volume")
        self.v0 = QDoubleSpinBox()
        self.v0.setRange(0.0, 500.0); self.v0.setDecimals(3); self.v0.setSuffix(" ml"); self.v0.setKeyboardTracking(False)
        self.v0.setToolTip("Set by the void runs (Runs tab, role Void). Typed in only when there is none.")
        self.fit_type = QComboBox()
        for _, t in FIT_LABELS:
            self.fit_type.addItem(t)
        self.rs_type = QComboBox()
        for _, t in RS_LABELS:
            self.rs_type.addItem(t)
        self.rs_type.setCurrentIndex(1)
        auto = QPushButton("Auto-assign")
        auto.setToolTip("Assign the six-protein mix (thyroglobulin, apoferritin, beta-amylase, yADH, "
                        "conalbumin, RNase A) to each standards run with six peaks before Vt")
        auto.clicked.connect(self.auto_assign)
        save = QPushButton("Save…")
        save.clicked.connect(self.save)
        load = QPushButton("Load…")
        load.clicked.connect(self.load_dialog)
        self.open_its_runs = QPushButton("Open its runs")   # 0.3.1
        self.open_its_runs.setToolTip("Open the Blue Dextran and standards runs this calibration was made from")
        self.open_its_runs.clicked.connect(self.open_calibration_runs)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.addRow("Column", self.name)
        form.addRow("Vt", self.vt)
        form.addRow("V0", self.v0)
        fits = QHBoxLayout()
        fits.addWidget(self.fit_type)
        fits.addWidget(self.rs_type)
        form.addRow("Fit", fits)
        btns = QHBoxLayout()
        for b in (auto, save, load):
            btns.addWidget(b)
        left = QVBoxLayout()
        left.addLayout(form)
        left.addLayout(btns)
        left.addWidget(self.open_its_runs)
        self.info = QLabel("Set run roles (Void, Standards) in the Runs tab.")
        self.info.setWordWrap(True)
        info_scroll = QScrollArea()          # 0.3.1 - long notes scroll instead of being cut off
        self.info.setFixedWidth(262)         # wraps inside the scroll area, never wider
        info_scroll.setWidget(self.info)
        info_scroll.setWidgetResizable(True)
        info_scroll.setFrameShape(QFrame.NoFrame)
        info_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left.addWidget(info_scroll, 1)
        left_w = QWidget(); left_w.setLayout(left); left_w.setMaximumWidth(285)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked
                                   | QAbstractItemView.EditKeyPressed)
        self.table.itemChanged.connect(self._item_changed)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        for c, wdt in ((0, 40), (1, 96), (2, 58), (4, 62), (5, 50), (6, 50), (7, 48)):
            self.table.setColumnWidth(c, wdt)

        self.fit_plot = pg.PlotWidget(background="k")
        self.fit_plot.setLabel("bottom", "Kav")
        self.fit_plot.setLabel("left", "log10 MW (Da)")
        for side in ("left", "bottom"):
            self.fit_plot.getAxis(side).enableAutoSIPrefix(False)
        self.fit_plot.setMinimumWidth(130)
        self.fit_plot.setMaximumWidth(150)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(left_w)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.fit_plot)

        for w in (self.v0, self.vt):
            w.valueChanged.connect(lambda _=None: self.refit())
        self.fit_type.currentIndexChanged.connect(lambda _: self.refit())
        self.rs_type.currentIndexChanged.connect(lambda _: self.refit())
        self.name.editingFinished.connect(self.refit)

    # ---- runs and V0 ------------------------------------------------------
    def _void_v0(self) -> dict:
        """{date: mean V0} from the void runs, and the overall mean under ''."""
        by_date: dict[str, list[float]] = {}
        for e in self.ws.runs_with_role("void"):
            if e.result.peaks.empty:
                continue
            by_date.setdefault(run_date(e.run.metadata), []).append(void_volume(e.result.peaks))
        out = {d: float(np.mean(v)) for d, v in by_date.items()}
        all_v = [x for v in by_date.values() for x in v]
        if all_v:
            out[""] = float(np.mean(all_v))
        return out

    def _v0_for(self, entry, voids: dict) -> float:
        d = run_date(entry.run.metadata)
        return voids.get(d, voids.get("", self.v0.value()))

    def refresh_runs(self) -> None:
        """Called when runs are added or removed, roles change or peaks are reprocessed.
        A calibration loaded from a file stays as it was (its own V0 too) until a
        run is marked as Standards in the Runs tab."""
        voids = self._void_v0()
        if self.ws.runs_with_role("standards"):
            self.source = "runs"
        elif self.source == "file":
            return          # nothing of the saved calibration depends on the open runs
        if self.source == "runs":
            self._building = True
            if "" in voids:
                self.v0.setValue(voids[""])
                self.v0.setEnabled(False)
            else:
                self.v0.setEnabled(True)
            self._building = False
            self._rows_from_runs(voids)
        self._fill_table()
        self.refit()

    def _rows_from_runs(self, voids: dict) -> None:
        old = {(r["run"], round(r["Ve"], 2)): r for r in self.rows}
        new = []
        for e in self.ws.runs_with_role("standards"):
            v0 = self._v0_for(e, voids)
            for ve in e.result.peaks["Ve_ml"]:
                ve = float(ve)
                prev = old.get((e.label, round(ve, 2)))
                if prev is None:   # peak moved a little with new settings: nearest within 0.05 ml
                    near = [r for (run, v), r in old.items() if run == e.label and abs(v - ve) < 0.05]
                    prev = near[0] if near else None
                if prev is not None:
                    new.append(dict(prev, Ve=ve, V0=v0))
                else:
                    new.append({"run": e.label, "V0": v0, "Ve": ve, "name": NONE, "mw": float("nan"),
                                "use": False})
        self.rows = new

    # ---- standards table --------------------------------------------------
    def _fill_table(self) -> None:
        self._building = True
        self.table.setRowCount(0)            # drops the old row widgets at once
        self.table.setRowCount(len(self.rows))
        for r, row in enumerate(self.rows):
            use = QCheckBox()
            use.setChecked(row["use"])
            use.toggled.connect(lambda on, r=r: self._edit(r, use=on))
            holder = QWidget(); hl = QHBoxLayout(holder); hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignCenter); hl.addWidget(use)
            self.table.setCellWidget(r, 0, holder)
            run = QTableWidgetItem(_short(row["run"]) if row["run"] else "saved file")
            run.setToolTip(f"{row['run']}\nV0 {row['V0']:.3f} ml" if row["run"] else "from the loaded file")
            run.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(r, 1, run)
            ve = QTableWidgetItem(f"{row['Ve']:.3f}")
            ve.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(r, 2, ve)
            combo = QComboBox()
            combo.setEditable(True)
            combo.addItem(NONE)
            combo.addItems([n for n, _ in PRESETS])
            combo.setCurrentText(row["name"])
            combo.lineEdit().setCursorPosition(0)
            combo.currentTextChanged.connect(lambda t, r=r: self._name_changed(r, t))
            self.table.setCellWidget(r, 3, combo)
            mw = QTableWidgetItem("" if math.isnan(row["mw"]) else f"{row['mw']:g}")
            mw.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            mw.setToolTip("Tap twice to type another MW (kDa)")
            self.table.setItem(r, 4, mw)
            for c in (5, 6, 7):
                it = QTableWidgetItem("")
                it.setFlags(Qt.ItemIsEnabled)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, c, it)
            rs = RS.get(row["name"])
            self.table.item(r, 5).setText("" if rs is None else f"{rs:.2f}")
        self._building = False

    def _name_changed(self, r, text):
        if self._building:
            return
        row = self.rows[r]
        row["name"] = text
        if text == NONE:
            row["use"] = False
        else:
            row["use"] = True
            mw = dict(PRESETS).get(text)
            if mw is not None:
                row["mw"] = mw
        # rebuild after this signal returns: the combo box that sent it is replaced
        QTimer.singleShot(0, self._fill_and_refit)

    def _fill_and_refit(self):
        self._fill_table()
        self.refit()

    def _item_changed(self, item):
        if self._building or item.column() != 4 or item.row() >= len(self.rows):
            return
        try:
            v = float(item.text().strip().replace(",", "."))
        except ValueError:
            v = float("nan")
        self._edit(item.row(), mw=v if v > 0 else float("nan"))

    def _edit(self, r, **kw):
        if self._building:
            return
        self.rows[r].update(kw)
        self.refit()

    def auto_assign(self) -> None:
        vt = self.vt.value()
        done, skipped = [], []
        kit = sorted(AUTO_KIT, key=lambda s: -s[1])
        for run in sorted({r["run"] for r in self.rows}):
            idx = [i for i, row in enumerate(self.rows) if row["run"] == run and row["Ve"] < vt]
            if len(idx) != len(kit):
                skipped.append(f"{_short(run)}: {len(idx)} peaks before Vt")
                continue
            for i in idx:
                self.rows[i].update(name=NONE, mw=float("nan"), use=False)
            for i, (name, mw) in zip(sorted(idx, key=lambda i: self.rows[i]["Ve"]), kit):
                self.rows[i].update(name=name, mw=mw, use=True)
            done.append(_short(run))
        if skipped:
            QMessageBox.information(self, "Auto-assign",
                                    f"Auto-assign is for the six-protein mix ({len(kit)} peaks before Vt).\n\n"
                                    + "\n".join(skipped) +
                                    "\n\nFor other runs, pick each peak's standard from the list.")
        self._fill_table()
        self.refit()

    # ---- fitting ----------------------------------------------------------
    def _conditions(self) -> dict:
        std = self.ws.runs_with_role("standards")
        c = {"void_runs": [e.label for e in self.ws.runs_with_role("void")],
             "standards_runs": [e.label for e in std]}
        if std:
            md, notes = std[0].run.metadata, std[0].run.notes
            c.update(column_type=md.get("Column_type"), flow_ml_min=md.get("Flowrate (ml/min)"),
                     aufs=md.get("AUFS_setting"), uv_monitor=md.get("UV_monitor"),
                     buffer=" ".join(str(notes.get("Buffer_A", "")).split()))
        return c

    def current_calibration(self) -> ColumnCalibration | None:
        if self.vt.value() <= self.v0.value():
            return None
        used = [r for r in self.rows if r["use"] and r["name"] != NONE and not math.isnan(r["mw"]) and r["mw"] > 0]
        v0 = self._void_v0().get("", self.v0.value()) if self.source == "runs" else self.v0.value()
        cal = ColumnCalibration(
            column=self.name.text().strip() or "column", V0_ml=v0, Vt_ml=self.vt.value(),
            standards=[Standard(r["name"], float(r["mw"]), float(r["Ve"]), run=r["run"],
                                V0_ml=float(r["V0"]) if r["run"] else None, rs_nm=RS.get(r["name"]))
                       for r in used],
            fit_type=FIT_LABELS[self.fit_type.currentIndex()][0],
            rs_fit_type=RS_LABELS[self.rs_type.currentIndex()][0],
            conditions=self._conditions() if self.source == "runs" else dict(self._file_conditions))
        if self.source == "runs":
            parts = []
            if cal.conditions.get("void_runs"):
                parts.append("V0 from " + ", ".join(cal.conditions["void_runs"]))
            if cal.conditions.get("standards_runs"):
                parts.append("standards from " + ", ".join(cal.conditions["standards_runs"]))
            cal.notes = "; ".join(parts)
        else:
            cal.notes = self._file_notes
        try:
            if len({s.name for s in cal.standards}) >= 2:
                cal.fit()
        except ValueError:
            pass
        return cal

    _file_conditions: dict = {}
    _file_notes: str = ""

    def refit(self) -> None:
        if self._building:
            return
        cal = self.current_calibration()
        self.fit_plot.clear()
        for r in range(self.table.rowCount()):
            for c in (6, 7):
                self.table.item(r, c).setText("")
        if cal is None or not cal.fitted:
            need = "three" if FIT_LABELS[self.fit_type.currentIndex()][0] == "quadratic" else "two"
            self.info.setText("Vt must be larger than V0." if cal is None else
                              f"Assign at least {need} different standards to fit.\n"
                              "Run roles (Void, Standards) are set in the Runs tab.")
            self.ws.calibration = cal if (cal is not None and cal.V0_ml > 0) else None
            self.ws.calibration_path = ""
            self.calibration_changed.emit()
            return
        for r, row in enumerate(self.rows):
            k = float(cal.kav(row["Ve"], row["V0"] if row["run"] else None))
            self.table.item(r, 6).setText(f"{k:.3f}")
            if row["use"] and not math.isnan(row["mw"]):
                fit = 10 ** np.polyval(cal.coeffs, k) / 1000.0
                self.table.item(r, 7).setText(f"{(fit / row['mw'] - 1) * 100:+.0f}")
        g = cal.grouped()
        self.fit_plot.plot(g["Kav"].to_numpy(), np.log10(g["MW_kDa"].to_numpy() * 1000), pen=None, symbol="o",
                           symbolSize=8, symbolBrush="#00FFFF")
        kk = np.linspace(cal.kav_min, cal.kav_max, 30)
        self.fit_plot.plot(kk, np.polyval(cal.coeffs, kk), pen=pg.mkPen("#9A9A9A", width=1))
        lines = [f"R² = {cal.r_squared:.3f}, {len(g)} standards"
                 + (f" ({int((g['n'] > 1).sum())} repeated)" if (g['n'] > 1).any() else ""),
                 f"MW range {10 ** np.polyval(cal.coeffs, cal.kav_max) / 1000:.0f}–"
                 f"{10 ** np.polyval(cal.coeffs, cal.kav_min) / 1000:.0f} kDa (Kav {cal.kav_min:.2f}–{cal.kav_max:.2f})"]
        if cal.rs_coeffs is not None:
            lines.append(f"Rs fit R² = {cal.rs_r_squared:.3f}" if cal.rs_r_squared is not None else "Rs fit")
        if self.source == "file":
            lines.append("Showing the saved file. To build a new one, set runs to "
                         "Void / Standards in the Runs tab.")
        self.info.setText("\n".join(lines))
        self.ws.calibration = cal
        self.ws.calibration_path = ""
        self.calibration_changed.emit()

    # ---- the runs a calibration came from (0.3.1) ---------------------------
    def calibration_runs(self) -> list[str]:
        """Void runs first, then standards runs, each once, from the calibration in use."""
        cal = self.ws.calibration
        if cal is None:
            return []
        c = cal.conditions or {}
        names = list(c.get("void_runs") or []) + list(c.get("standards_runs") or [])
        names += [s.run for s in cal.standards if s.run]
        return list(dict.fromkeys(n for n in names if n))

    def _run_folders(self) -> list[str]:
        here = str(self.store.value("run_dir", "") or "")
        return [here, os.path.expanduser("~/FPLC_Run_Data")]

    def open_calibration_runs(self) -> None:
        names = self.calibration_runs()
        if not names:
            QMessageBox.information(self, "Open its runs",
                                    "This calibration does not name the runs it was made from.")
            return
        open_now = {e.label for e in self.ws.runs}
        found, missing = [], []
        for n in names:
            if n in open_now:
                continue
            p = find_run_file(n, self._run_folders())
            (found.append(p) if p else missing.append(n))
        if missing:
            QMessageBox.information(
                self, "Open its runs",
                "These runs were not found in " + " or ".join(dict.fromkeys(f for f in self._run_folders() if f))
                + ":\n\n" + "\n".join(missing)
                + "\n\nOpen them with Open runs… if they were moved.")
        if found:
            self.open_runs_requested.emit(found)

    def _runs_text(self) -> str:
        cal = self.ws.calibration
        c = (cal.conditions or {}) if cal else {}
        parts = []
        if c.get("void_runs"):
            parts.append("V0 run:\n  " + "\n  ".join(c["void_runs"]))
        if c.get("standards_runs"):
            parts.append("Standards runs:\n  " + "\n  ".join(c["standards_runs"]))
        return "\n".join(parts)

    # ---- files ------------------------------------------------------------
    def _default_dir(self) -> str:
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "columns")
        return str(self.store.value("calibration_dir", here))

    def save(self) -> None:
        cal = self.ws.calibration
        if cal is None or not cal.fitted:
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
        self.calibration_changed.emit()

    def load_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load calibration", self._default_dir(), "Calibration (*.json)")
        if path:
            self.load(path)

    def load(self, path: str) -> None:
        try:
            cal = ColumnCalibration.load(path)
            if not cal.fitted and len(cal.standards) >= 2:
                cal.fit()
        except Exception as e:
            QMessageBox.warning(self, "Load calibration", f"Could not read {path}:\n{e}")
            return
        self._building = True
        self.source = "file"
        self._file_conditions = dict(cal.conditions or {})
        self._file_notes = cal.notes
        self.name.setText(cal.column)
        self.name.setCursorPosition(0)
        self.v0.setValue(cal.V0_ml)
        self.v0.setEnabled(True)
        self.vt.setValue(cal.Vt_ml)
        self.fit_type.setCurrentIndex([k for k, _ in FIT_LABELS].index(cal.fit_type)
                                      if cal.fit_type in dict(FIT_LABELS) else 0)
        self.rs_type.setCurrentIndex([k for k, _ in RS_LABELS].index(cal.rs_fit_type)
                                     if cal.rs_fit_type in [k for k, _ in RS_LABELS] else 1)
        self.rows = [{"run": s.run, "V0": cal.V0_ml if s.V0_ml is None else s.V0_ml, "Ve": s.Ve_ml,
                      "name": s.name, "mw": s.mw_kDa, "use": True} for s in cal.standards]
        self._building = False
        self._fill_table()
        self.refit()
        self.ws.calibration_path = path
        self.store.setValue("calibration_dir", os.path.dirname(path))
        self.store.setValue("calibration_file", path)
        runs = self._runs_text()
        self.info.setText(self.info.text() + f"\nLoaded: {os.path.basename(path)}" + (f"\n{runs}" if runs else ""))
        self.calibration_changed.emit()
