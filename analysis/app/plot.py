"""The chromatogram: every visible run overlaid, the active run's peaks,
fraction marks and PumpB %, and V0/Vt when a calibration is in use."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer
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
        self._step_lines: list = []        # 0.3.2 - step lines whose labels are kept tidy
        self.plotItem.vb.sigRangeChanged.connect(lambda *_: self._place_step_labels())
        self.plotItem.vb.sigResized.connect(lambda *_: self._place_step_labels())

    def _place_step_labels(self):
        """0.3.2 - a step's label shows only while its line is in view (a line just off
        the left edge left its text over the y-axis), and moves down, out of the
        legend's way, where the two would overlap."""
        if not self._step_lines:
            return
        (x0, x1), _ = self.plotItem.vb.viewRange()
        legend = self.legend.sceneBoundingRect() if self.legend.isVisible() else None
        placed = []
        for line, pos in self._step_lines:
            lab = line.label
            inside = x0 <= line.value() <= x1
            lab.setVisible(inside)
            if not inside:
                continue
            # near the right edge the text goes to the left of its line, so it stays in view
            lab.anchors = [(1, 0), (1, 0)] if line.value() > x0 + 0.8 * (x1 - x0) else [(0, 0), (0, 0)]
            for p in [pos - 0.07 * k for k in range(12)]:
                if p < 0.12:
                    p = pos
                    break
                lab.setPosition(p)
                r = lab.sceneBoundingRect()
                if (legend is None or not r.intersects(legend)) and not any(r.intersects(q) for q in placed):
                    break
            lab.setPosition(p)
            placed.append(lab.sceneBoundingRect())

    def _sync_pumpB(self):
        self.pumpB_view.setGeometry(self.plotItem.vb.sceneBoundingRect())
        self.pumpB_view.linkedViewChanged(self.plotItem.vb, self.pumpB_view.XAxis)

    def draw(self, ws: Workspace, axis: str = "volume", show_mw: bool = False,
             selected_peak: int | None = None, keep_view: bool = False) -> None:
        view = self.plotItem.vb.viewRange() if keep_view else None
        self.plotItem.clear()
        self.legend.clear()
        self._step_lines = []
        if self._pumpB_curve is not None:
            self.pumpB_view.removeItem(self._pumpB_curve)
            self._pumpB_curve = None
        kav_axis = axis == "kav" and ws.calibration is not None
        if kav_axis:
            self.setLabel("bottom", "Kav")
        else:   # 0.3 - say what 0 ml is for the active run
            act = ws.active_entry()
            zero = act.run.zero_label() if act is not None else ""
            self.setLabel("bottom", f"Volume (ml) · 0 = {zero}" if zero else "Volume (ml)")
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
            # 0.3 - range from the runs' own data: the plot clips traces to the view for speed,
            # so its auto-range only saw what was already in view (it cut off the part
            # recorded before the injection)
            xs, ys = [], []
            for e in ws.runs:
                if e.visible:
                    xv, yv = ws.x_values(e, axis), ws.y_values(e)
                    ok = np.isfinite(xv) & np.isfinite(yv)
                    xs.append(xv[ok]); ys.append(yv[ok])
            xs = np.concatenate(xs) if xs else np.array([])
            ys = np.concatenate(ys) if ys else np.array([])
            if xs.size:
                x0, x1 = float(xs.min()), float(xs.max())
                act = ws.active_entry()
                if act is not None and act.visible and len(act.run.steps) > 1 and not kav_axis:
                    # the whole method of the active run, as in FPLC_GUI (UV-off steps show empty)
                    x0 = min(x0, act.run.steps[0]["start"] - act.run.zero_ml)
                    x1 = max(x1, act.run.steps[-1]["end"] - act.run.zero_ml)
                y0, y1 = min(float(ys.min()), 0.0), float(ys.max())
                px, py = 0.03 * max(x1 - x0, 1e-6), 0.03 * max(y1 - y0, 1e-6)
                self.plotItem.vb.setRange(xRange=(x0 - px, x1 + px), yRange=(y0 - py, y1 + py), padding=0)
            else:
                self.plotItem.vb.enableAutoRange()
                self.plotItem.vb.autoRange(padding=0.03)
            (y0, y1) = self.plotItem.vb.viewRange()[1]
            y1 = max(y1 + 0.25 * (y1 - y0), self._label_top + 0.05 * (y1 - y0))   # room for peak labels
            self.plotItem.vb.setYRange(y0, y1, padding=0)
        self._sync_pumpB()
        QTimer.singleShot(0, self._place_step_labels)   # once the legend has its size

    def _draw_steps(self, ws, e, axis):
        """0.3 - dashed line and label at the start of each method step of the active run
        (and at the end of the method), as in FPLC_GUI's plot."""
        steps = e.run.steps
        if len(steps) < 2:
            return
        pen = pg.mkPen(theme.STEP_COLOUR, width=1, style=Qt.DashLine)
        total = max(steps[-1]["end"] - steps[0]["start"], 1e-9)
        level, prev = 0, None
        for st in steps:
            level = (level + 1) % 3 if prev is not None and st["start"] - prev < 0.15 * total else 0
            prev = st["start"]
            label = f"{st['step']} {st['valve']}" + (" grad." if st["mode"].lower().startswith("grad") else "") \
                + ("" if st["uv"] else " (UV off)")
            for xv, lab in ((st["start"], label),) + (((st["end"], None),) if st is steps[-1] else ()):
                xv = xv - e.run.zero_ml
                if axis == "kav" and ws.calibration is not None:
                    xv = float(ws.calibration.kav(np.array([xv]))[0])
                line = pg.InfiniteLine(pos=xv, angle=90, pen=pen, movable=False, label=lab,
                                       labelOpts={"position": 0.86 - 0.07 * level, "color": theme.STEP_COLOUR,
                                                  "anchors": [(0, 0), (0, 0)]})
                self.addItem(line, ignoreBounds=True)
                if lab:
                    self._step_lines.append((line, 0.86 - 0.07 * level))

    def _draw_active(self, ws, e, axis, show_mw, selected_peak):
        x, y = ws.x_values(e, axis), ws.y_values(e)
        self._draw_steps(ws, e, axis)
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
