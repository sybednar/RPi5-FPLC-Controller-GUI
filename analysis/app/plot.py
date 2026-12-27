"""The chromatogram: every visible run overlaid, the active run's peaks,
fraction marks and PumpB %, and V0/Vt when a calibration is in use."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QApplication

from . import theme
from .model import Workspace


class ChromatogramPlot(pg.PlotWidget):
    def __init__(self, parent=None):
        super().__init__(parent, background="k")
        self.plotItem.showGrid(x=False, y=False)
        for side in ("left", "bottom", "right"):
            self.plotItem.getAxis(side).enableAutoSIPrefix(False)
        self.legend = self.plotItem.addLegend(offset=(-10, 10), labelTextSize="9pt")
        self.plotItem.setClipToView(True)
        self.plotItem.setDownsampling(auto=True, mode="peak")
        # PumpB % on its own right-hand axis
        self.pumpB_view = pg.ViewBox()
        self.plotItem.scene().addItem(self.pumpB_view)
        self.plotItem.getAxis("right").linkToView(self.pumpB_view)
        self.pumpB_view.setXLink(self.plotItem)
        self.pumpB_view.setYRange(0, 100)
        self.plotItem.vb.sigResized.connect(self._sync_pumpB)
        self._pumpB_curve = None

    def _sync_pumpB(self):
        self.pumpB_view.setGeometry(self.plotItem.vb.sceneBoundingRect())
        self.pumpB_view.linkedViewChanged(self.plotItem.vb, self.pumpB_view.XAxis)

    def draw(self, ws: Workspace, axis: str = "volume", show_mw: bool = False,
             selected_peak: int | None = None, keep_view: bool = False) -> None:
        view = self.plotItem.vb.viewRange() if keep_view else None
        self.plotItem.clear()
        self.legend.clear()
        if self._pumpB_curve is not None:
            self.pumpB_view.removeItem(self._pumpB_curve)
            self._pumpB_curve = None
        kav_axis = axis == "kav" and ws.calibration is not None
        self.setLabel("bottom", "Kav" if kav_axis else "Elution volume", units=None if kav_axis else "ml")
        any_scaled = any(e.scale_to_max for e in ws.runs if e.visible)
        self.setLabel("left", "A280 (AU, scaled ÷ max)" if any_scaled else "A280 (AU)")

        active = ws.active_entry()
        if active is not None:
            md = active.run.metadata
            sample = " ".join(str(active.run.notes.get("Sample", "")).split())
            title = f"{md.get('Column_type', '')}: {md.get('Year/Date/Time', active.label)}"
            title += f" - {sample}" if sample else ""
            title += f"   ·   {md['Flowrate (ml/min)']} ml/min" if "Flowrate (ml/min)" in md else ""
            self.setTitle(title, size="10pt", color="#DDDDDD")
        else:
            self.setTitle(None)
        for i, e in enumerate(ws.runs):
            if not e.visible:
                continue
            x, y = ws.x_values(e, axis), ws.y_values(e)
            width = 2.5 if e is active else 1.3
            name = e.label + (" (scaled)" if e.scale_to_max else "")
            self.plot(x, y, pen=pg.mkPen(e.colour, width=width), name=name, connect="finite")

        self._label_top = -np.inf
        if active is not None and active.visible and active.result is not None:
            self._draw_active(ws, active, axis, show_mw, selected_peak)

        if ws.calibration is not None:
            marks = [(0.0, "V0"), (1.0, "Vt")] if kav_axis else \
                [(ws.calibration.V0_ml, "V0"), (ws.calibration.Vt_ml, "Vt")]
            for xv, lab in marks:
                self.addItem(pg.InfiniteLine(pos=xv, angle=90, label=lab,
                                             pen=pg.mkPen(theme.GUIDE_COLOUR, width=1, style=Qt.DashLine),
                                             labelOpts={"position": 0.95, "color": theme.GUIDE_COLOUR}))
        if view is not None:
            y0, y1 = view[1]
            if np.isfinite(self._label_top) and self._label_top > y1:   # keep raised labels in sight
                y1 = self._label_top + 0.03 * (y1 - y0)
            self.plotItem.vb.setRange(xRange=view[0], yRange=(y0, y1), padding=0)
        else:
            self.plotItem.vb.enableAutoRange()
            self.plotItem.vb.autoRange(padding=0.03)   # now, so a later keep_view reads the real range
            (y0, y1) = self.plotItem.vb.viewRange()[1]
            y1 = max(y1 + 0.25 * (y1 - y0), self._label_top + 0.05 * (y1 - y0))   # room for peak labels
            self.plotItem.vb.setYRange(y0, y1, padding=0)
        self._sync_pumpB()

    def _draw_active(self, ws, e, axis, show_mw, selected_peak):
        x, y = ws.x_values(e, axis), ws.y_values(e)
        idx = e.result.peak_index
        rows = ws.peak_rows()
        finite = y[np.isfinite(y)]
        top = float(finite.max()) if finite.size else 1.0
        # AsLS on: the trace before the baseline was removed, and the baseline, faint
        if ws.settings.baseline == "asls" and not e.scale_to_max:
            raw = e.result.smoothed + e.result.baseline
            self.plot(x, raw, pen=pg.mkPen(theme.RAW_COLOUR, width=1), connect="finite", name="Before baseline")
            self.plot(x, e.result.baseline, pen=pg.mkPen(theme.RAW_COLOUR, width=1, style=Qt.DotLine),
                      connect="finite", name="Baseline")
        # fraction marks: short ticks along the bottom, where each tube starts at the UV cell
        # (mark volume minus the delay to the collector)
        fm = e.run.frac_mark_index
        if len(fm):
            h = 0.04 * top
            v = e.run.volume[fm] - ws.fractions.delay_ml
            xm = ws.calibration.kav(v) if (axis == "kav" and ws.calibration is not None) else v
            xs = np.repeat(xm, 2)
            ys = np.tile([0.0, h], len(fm))
            # a plain curve item: the plot's downsampling would break up the pairs and slant the ticks
            ticks = pg.PlotCurveItem(xs, ys, pen=pg.mkPen(theme.FRACTION_COLOUR, width=1), connect="pairs")
            self.addItem(ticks)
            self.legend.addItem(ticks, "Fractions")
        # peak markers and numbers
        if len(idx):
            self.plot(x[idx], y[idx], pen=None, symbol="t", symbolSize=9,
                      symbolBrush=theme.MARKER_COLOUR, symbolPen=None)
            # labels of peaks close together are stacked one above the other, so they don't overlap
            span = float(np.nanmax(x) - np.nanmin(x)) if np.isfinite(x).any() else 1.0
            gap = (0.07 if show_mw else 0.025) * span
            # height of one label in AU, from the font and the plot's height on screen
            lines = 2 if show_mw else 1
            line_px = QFontMetrics(QApplication.font()).height()
            h_px = self.plotItem.vb.height() or 300.0
            y_span = (1.0 + (0.45 if show_mw else 0.25)) * max(top, 1e-6)   # about the range shown
            label_h = (lines * line_px + 6) * y_span / max(h_px, 50.0)
            placed: list[tuple[float, float]] = []          # (x, bottom) of labels already drawn
            for n, (i, r) in enumerate(zip(idx, rows), start=1):
                text = str(n)
                if show_mw and np.isfinite(r.get("MW_kDa", np.nan)):
                    text += f"\n{r['MW_kDa']:.0f} kDa"
                xi, yi = float(x[i]), float(y[i])
                near = (np.abs(x - xi) < 0.4 * gap) & np.isfinite(y)
                ly = max(yi, float(y[near].max())) if near.any() else yi   # clear a taller neighbour
                moved = True
                while moved:                                 # move up past any label it would hit
                    moved = False
                    for px, py in placed:
                        if abs(xi - px) < gap and py - label_h < ly < py + label_h:
                            ly, moved = py + label_h, True
                placed.append((xi, ly))
                self._label_top = max(self._label_top, ly + label_h)
                lab = pg.TextItem(text, color=theme.MARKER_COLOUR, anchor=(0.5, 1.15))
                if ly > yi:            # thin leader from the peak up to its raised label
                    self.plot([xi, xi], [yi, ly], pen=pg.mkPen(theme.GUIDE_COLOUR, width=1, style=Qt.DotLine))
                lab.setPos(xi, ly)
                self.addItem(lab)
            if selected_peak is not None and 0 <= selected_peak < len(idx):
                i = idx[selected_peak]
                self.addItem(pg.InfiniteLine(pos=float(x[i]), angle=90,
                                             pen=pg.mkPen(theme.SELECT_COLOUR, width=1.5)))
        # PumpB %, only when the run used pump B
        pb = e.run.pumpB_percent
        if pb is not None and np.nanmax(np.nan_to_num(pb)) > 0:
            self.plotItem.showAxis("right")
            self.plotItem.getAxis("right").setLabel("PumpB", units="%")
            self._pumpB_curve = pg.PlotCurveItem(x, pb, pen=pg.mkPen(theme.PUMPB_COLOUR, width=1.5, style=Qt.DashLine),
                                                 connect="finite")
            self.pumpB_view.addItem(self._pumpB_curve)
        else:
            self.plotItem.hideAxis("right")
