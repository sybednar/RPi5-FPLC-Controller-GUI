"""Fractions tab: what went into each tube of the active run, and how much
protein, from A280.

    mg/ml = A280 / (response factor x E x path)

E (A280 of a 1 mg/ml solution in 1 cm, "Abs 0.1 %") belongs to the protein, so
it is set per run. The delay (UV cell to the collector's outlet), path length
and response factor belong to the instrument and are remembered between
sessions. Tube volumes are shifted back by the delay, so the tube numbers match
what the collector actually caught.
"""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QDoubleSpinBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from fplc_analysis import FractionSettings

from .model import Workspace

COLS = [("Tube", "fraction", "{:.0f}"), ("Start\n(ml)", "start_ml", "{:.2f}"), ("End\n(ml)", "end_ml", "{:.2f}"),
        ("Mean A280\n(AU)", "mean_AU", "{:.4f}"), ("mg/ml", "mg_ml", "{:.3f}"), ("µg", "ug", "{:.1f}"),
        ("Peak", "peak", "{}")]


def _spin(lo, hi, dec, step, suffix="", special=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi); s.setDecimals(dec); s.setSingleStep(step); s.setKeyboardTracking(False)
    if suffix:
        s.setSuffix(suffix)
    if special:
        s.setSpecialValueText(special)
    return s


class FractionsTab(QWidget):
    settings_changed = Signal()     # delay, path or response factor (instrument)
    protein_changed = Signal()      # E or injected amount of the active run

    def __init__(self, ws: Workspace, store, parent=None):
        super().__init__(parent)
        self.ws = ws
        self.store = store
        self.injected: dict[str, float] = {}      # run label -> µg loaded
        self._loading = False

        self.e = _spin(0.0, 10.0, 3, 0.01, special="not set")
        self.e.setToolTip("A280 of a 1 mg/ml solution (1 cm), Abs 0.1 %, for the protein in this run.\n"
                          "From ProtParam, or e.g. BSA 0.667 (0.622 measured here), IgG 1.38.")
        self.load = _spin(0.0, 1e6, 1, 10.0, " µg", special="not set")
        self.load.setToolTip("Protein loaded on the column, for the recovery")
        self.delay = _spin(0.0, 5.0, 3, 0.005, " ml")
        self.delay.setToolTip("UV flow cell to the collector outlet (0.212 ml measured 23 Dec 2026)")
        self.path = _spin(0.01, 2.0, 2, 0.05, " cm")
        self.path.setToolTip("UV-M II flow cell path length (0.5 cm)")
        self.rf = _spin(0.05, 2.0, 3, 0.01)
        self.rf.setToolTip("UV-M II reading / spectrophotometer reading (0.76 from five BSA runs, 23 Dec 2026)")
        f = self.ws.fractions
        for w, key, default in ((self.delay, "delay_ml", f.delay_ml), (self.path, "path_cm", f.path_cm),
                                (self.rf, "response_factor", f.response_factor)):
            try:
                w.setValue(float(self.store.value(f"fractions/{key}", default)))
            except (TypeError, ValueError):
                w.setValue(default)
        self._read_instrument()

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.addRow("E (Abs 0.1 %)", self.e)
        form.addRow("Loaded", self.load)
        form.addRow("Delay", self.delay)
        form.addRow("Path", self.path)
        form.addRow("Response", self.rf)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        left = QVBoxLayout()
        left.addLayout(form)
        left.addWidget(self.summary)
        left.addStretch(1)
        left_w = QWidget(); left_w.setLayout(left); left_w.setMaximumWidth(330)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels([c[0] for c in COLS])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(left_w)
        lay.addWidget(self.table, 1)

        for w in (self.delay, self.path, self.rf):
            w.valueChanged.connect(self._instrument_edited)
        self.e.valueChanged.connect(self._protein_edited)
        self.load.valueChanged.connect(self._protein_edited)

    # ---- settings ---------------------------------------------------------
    def _read_instrument(self):
        f = self.ws.fractions
        f.delay_ml, f.path_cm, f.response_factor = self.delay.value(), self.path.value(), self.rf.value()

    def _instrument_edited(self, _=None):
        if self._loading:
            return
        self._read_instrument()
        f = self.ws.fractions
        for key in ("delay_ml", "path_cm", "response_factor"):
            self.store.setValue(f"fractions/{key}", getattr(f, key))
        self.settings_changed.emit()

    def _protein_edited(self, _=None):
        if self._loading:
            return
        e = self.ws.active_entry()
        if e is None:
            return
        e.abs_01pct = self.e.value() or None
        if self.load.value() > 0:
            self.injected[e.label] = self.load.value()
        else:
            self.injected.pop(e.label, None)
        self.protein_changed.emit()

    # ---- table ------------------------------------------------------------
    def refresh(self) -> None:
        e = self.ws.active_entry()
        self._loading = True
        self.e.setValue((e.abs_01pct or 0.0) if e is not None else 0.0)
        self.load.setValue(self.injected.get(e.label, 0.0) if e is not None else 0.0)
        self.e.setEnabled(e is not None)
        self.load.setEnabled(e is not None)
        self._loading = False
        df = self.ws.fraction_rows()
        self.table.setRowCount(len(df))
        for r, row in enumerate(df.to_dict("records")):
            for c, (_, key, fmt) in enumerate(COLS):
                v = row.get(key)
                text = "" if v is None or v == "" or (isinstance(v, float) and math.isnan(v)) else fmt.format(v)
                it = QTableWidgetItem(text)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if row.get("peak"):
                    it.setForeground(QColor("#00FFFF"))
                self.table.setItem(r, c, it)
        self.summary.setText(self._summary(e, df))

    def _summary(self, e, df) -> str:
        if e is None:
            return "Open a run."
        if df.empty:
            return "No fraction marks in this run."
        lines = [f"{len(df)} tubes, {df['start_ml'].iloc[0]:.2f}–{df['end_ml'].iloc[-1]:.2f} ml"]
        if not e.abs_01pct:
            lines.append("Set E to get mg/ml and µg.")
            return "\n".join(lines)
        total = float(np.nansum(df["ug"]))
        lines.append(f"In the tubes: {total:.0f} µg")
        rows = self.ws.peak_rows()
        peaks = [r for r in rows if np.isfinite(r.get("ug", np.nan))]
        if peaks:
            lines.append("Peaks: " + ", ".join(f"{r['peak']}: {r['ug']:.0f}" for r in peaks) + " µg")
        load = self.injected.get(e.label)
        if load:
            lines.append(f"Recovery {100 * total / load:.0f} % of {load:.0f} µg")
        return "\n".join(lines)
