"""FPLC Analysis main window."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from fplc_analysis import __version__ as CORE_VERSION

from . import export, theme
from .calibration_tab import CalibrationTab
from .fractions_tab import FractionsTab
from .model import Workspace
from .peaks_tab import PeaksTab
from .plot import ChromatogramPlot
from .runs_tab import RunsTab

APP_VERSION = CORE_VERSION


class MainWindow(QMainWindow):
    def __init__(self, store: QSettings | None = None):
        super().__init__()
        self.setWindowTitle(f"FPLC Analysis {APP_VERSION}")
        self.store = store or QSettings("FPLC", "FPLC_Analysis")
        self.ws = Workspace()
        self.selected_peak: int | None = None

        # top row
        open_btn = QPushButton("Open runs…")
        open_btn.clicked.connect(self.open_runs_dialog)
        save_btn = QPushButton("Save results…")
        save_btn.clicked.connect(self.save_results_dialog)
        self.axis = QComboBox()
        self.axis.addItems(["Volume (ml)", "Kav"])
        self.axis.currentIndexChanged.connect(lambda _: self.redraw())
        self.show_mw = QCheckBox("MW labels")
        self.show_mw.toggled.connect(lambda _: self.redraw(keep_view=True))
        fit_btn = QPushButton("Fit view")
        fit_btn.clicked.connect(lambda: self.redraw())
        self.cal_label = QLabel("Calibration: none")
        self.cal_label.setStyleSheet("color: #BBBBBB;")
        self.cal_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # never widens the window
        top = QHBoxLayout()
        top.setContentsMargins(4, 2, 4, 2)
        for w in (open_btn, save_btn, QLabel("x-axis"), self.axis, self.show_mw, fit_btn):
            top.addWidget(w)
        top.addWidget(self.cal_label, 1)
        top.setAlignment(self.cal_label, Qt.AlignRight | Qt.AlignVCenter)

        self.plot = ChromatogramPlot()
        self.runs_tab = RunsTab(self.ws)
        self.peaks_tab = PeaksTab(self.ws.settings)
        self.cal_tab = CalibrationTab(self.ws, self.store)
        self.cal_tab.open_runs_requested.connect(self.open_runs)   # 0.3.1
        self.frac_tab = FractionsTab(self.ws, self.store)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.runs_tab, "Runs")
        self.tabs.addTab(self.peaks_tab, "Peaks")
        self.tabs.addTab(self.frac_tab, "Fractions")
        self.tabs.addTab(self.cal_tab, "Calibration")

        split = QSplitter(Qt.Vertical)
        split.addWidget(self.plot)
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([400, 260])
        split.setChildrenCollapsible(False)
        self.split = split

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        lay.addLayout(top)
        lay.addWidget(split, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage(f"fplc_analysis {CORE_VERSION}")

        self.runs_tab.add_requested.connect(self.open_runs_dialog)
        self.runs_tab.remove_requested.connect(self.remove_run)
        self.runs_tab.clear_requested.connect(self.clear_runs)
        self.runs_tab.changed.connect(self.after_display_changed)
        self.peaks_tab.settings_changed.connect(self.reprocess)
        self.peaks_tab.peak_selected.connect(self.select_peak)
        self.cal_tab.calibration_changed.connect(self.after_calibration_changed)
        self.runs_tab.role_changed.connect(self.after_roles_changed)
        self.peaks_tab.s_edited.connect(self.set_s_value)
        self.peaks_tab.zero_changed.connect(self.on_zero_changed)      # 0.3
        self.peaks_tab.steps_changed.connect(self.on_steps_changed)    # 0.3
        self.frac_tab.settings_changed.connect(self.reprocess)
        self.frac_tab.protein_changed.connect(self.update_peaks)

        last_cal = self.store.value("calibration_file", "")
        if last_cal and os.path.exists(str(last_cal)):
            self.cal_tab.load(str(last_cal))
        self.after_calibration_changed()

    # ---- runs -------------------------------------------------------------
    def open_runs_dialog(self) -> None:
        start = str(self.store.value("run_dir", os.path.expanduser("~/FPLC_Run_Data")))
        if not os.path.isdir(start):
            start = os.path.expanduser("~")
        paths, _ = QFileDialog.getOpenFileNames(self, "Open FPLC runs", start, "FPLC runs (*.csv)")
        if paths:
            self.store.setValue("run_dir", os.path.dirname(os.path.dirname(paths[0])))
            self.open_runs(paths)

    def open_runs(self, paths) -> None:
        problems = []
        for p in paths:
            if p.endswith("_run_notes.csv") or p.endswith("_processed.csv"):
                continue
            try:
                self.ws.add_run(p)
            except Exception as e:
                problems.append(f"{os.path.basename(p)}: {e}")
        if problems:
            QMessageBox.warning(self, "Open runs", "Some files could not be opened:\n\n" + "\n".join(problems))
        self.after_runs_changed(refit_calibration=True)

    def remove_run(self, index: int) -> None:
        self.ws.remove_run(index)
        self.after_runs_changed(refit_calibration=True)

    def clear_runs(self) -> None:
        while self.ws.runs:
            self.ws.remove_run(0)
        self.after_runs_changed(refit_calibration=True)

    def after_runs_changed(self, refit_calibration: bool = False) -> None:
        self.selected_peak = None
        self.runs_tab.refresh()
        if refit_calibration:
            self.cal_tab.refresh_runs()
        self.update_peaks()
        self.redraw()

    def after_roles_changed(self) -> None:
        self.cal_tab.refresh_runs()

    def set_s_value(self, ve: float, value) -> None:
        e = self.ws.active_entry()
        if e is None:
            return
        key = round(ve, 2)
        if value is None:
            e.s_values.pop(key, None)
        else:
            e.s_values[key] = float(value)
        # rebuild after the edit that sent this has finished
        QTimer.singleShot(0, self.update_peaks)

    # ---- 0.3: zero point and steps of the active run --------------------------
    def on_zero_changed(self, mode: str, step, manual_ml: float) -> None:
        e = self.ws.active_entry()
        if e is None:
            return
        self.ws.set_zero(e, mode, step, manual_ml)
        self._after_run_changed()

    def on_steps_changed(self, steps) -> None:
        e = self.ws.active_entry()
        if e is None:
            return
        self.ws.set_peak_steps(e, steps)
        self._after_run_changed()

    def _after_run_changed(self) -> None:
        self.selected_peak = None
        self.cal_tab.refresh_runs()
        # rebuild after the selector that sent the change has finished its own signal
        QTimer.singleShot(0, lambda: (self.update_peaks(), self.redraw(keep_view=False)))

    def after_display_changed(self) -> None:
        """Show / scale / colour / active changed in the runs table (no rebuild
        of that table here: the widget that sent the change is still in use)."""
        self.selected_peak = None
        self.update_peaks()
        self.redraw(keep_view=True)

    # ---- processing -------------------------------------------------------
    def reprocess(self) -> None:
        self.peaks_tab.read_settings(self.ws.settings)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.ws.reanalyse()
        finally:
            QApplication.restoreOverrideCursor()
        self.selected_peak = None
        self.cal_tab.refresh_runs()
        self.runs_tab.refresh()
        self.update_peaks()
        self.redraw(keep_view=True)

    def update_peaks(self) -> None:
        e = self.ws.active_entry()
        self.frac_tab.refresh()
        self.update_warnings()
        self.peaks_tab.show_run(e)   # 0.3
        if e is None:
            self.peaks_tab.show_peaks([], "Open a run to find its peaks.")
            return
        if e.error:
            self.peaks_tab.show_peaks([], f"{e.label}: processing failed ({e.error})")
            return
        rows = self.ws.peak_rows()
        status = f"{e.label}: {len(rows)} peaks\n0 ml = {e.run.zero_label()}"
        if self.ws.calibration is not None and self.ws.calibration.fitted:
            status += f"\nMW from: {self.ws.calibration.column}"
            if self.ws.calibration.rs_coeffs is not None:
                status += "\nType S values in the S column for Siegel–Monty masses."
        self.peaks_tab.show_peaks(rows, status)

    def update_warnings(self) -> None:
        cal = self.ws.calibration
        if cal is None:
            text, tip = "Calibration: none", ""
        else:
            fitted = f"R² {cal.r_squared:.3f}" if cal.fitted else "not fitted"
            source = os.path.basename(self.ws.calibration_path) or "unsaved"
            text = f"{cal.column} · {fitted}" + ("" if self.ws.calibration_path else " · unsaved")
            tip = (f"Calibration: {cal.column}\nV0 {cal.V0_ml:.3f} ml, Vt {cal.Vt_ml:.2f} ml\n"
                   f"{fitted}\nFile: {source}")
        warn = self.ws.warnings()
        if warn:
            text = "⚠ " + warn[0] + (f" (+{len(warn) - 1})" if len(warn) > 1 else "")
            tip = "\n".join(warn) + ("\n\n" + tip if tip else "")
            self.cal_label.setStyleSheet("color: #FFB347;")
        else:
            self.cal_label.setStyleSheet("color: #BBBBBB;")
        self.cal_label.setText(text)
        self.cal_label.setToolTip(tip)

    def select_peak(self, row: int) -> None:
        self.selected_peak = row if row >= 0 else None
        self.redraw(keep_view=True)

    def after_calibration_changed(self) -> None:
        cal = self.ws.calibration
        kav_item = self.axis.model().item(1)
        kav_item.setEnabled(cal is not None)
        if cal is None and self.axis.currentIndex() == 1:
            self.axis.setCurrentIndex(0)
        self.update_peaks()
        self.redraw(keep_view=self.axis.currentIndex() == 0)

    # ---- plot -------------------------------------------------------------
    def redraw(self, keep_view: bool = False) -> None:
        axis = "kav" if self.axis.currentIndex() == 1 else "volume"
        self.plot.draw(self.ws, axis=axis, show_mw=self.show_mw.isChecked(),
                       selected_peak=self.selected_peak, keep_view=keep_view and bool(self.ws.runs))

    # ---- saving -----------------------------------------------------------
    def save_results_dialog(self) -> None:
        e = self.ws.active_entry()
        if e is None or e.result is None:
            QMessageBox.information(self, "Save results", "Open a run first; the active run is the one saved.")
            return
        out = export.default_dir(self.ws)
        os.makedirs(out, exist_ok=True)
        folder = QFileDialog.getExistingDirectory(self, "Save results to folder", out)
        if folder:
            paths = self.save_results(folder)
            QMessageBox.information(self, "Save results", "Saved:\n" + "\n".join(os.path.basename(p) for p in paths))

    def save_results(self, folder: str) -> list[str]:
        e = self.ws.active_entry()
        base = os.path.join(folder, f"{e.label}_processed")
        export.write_processed_csv(self.ws, base + ".csv")
        export.write_png(self.plot, base + ".png")
        return [base + ".csv", base + ".png"]


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    theme.apply(app)
    w = MainWindow()
    w.resize(1024, 740)
    if argv:
        w.open_runs([os.path.abspath(a) for a in argv])
    screen = app.primaryScreen()
    if screen is not None and screen.availableGeometry().height() <= 800:
        w.showMaximized()
    else:
        w.show()
    return app.exec()
