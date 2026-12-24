"""Save the active run's processed data, peak table and plot."""
from __future__ import annotations

import csv
import os

import numpy as np

from .model import Workspace

PEAK_KEYS = [("peak", "Peak"), ("Ve_ml", "Ve (ml)"), ("Kav", "Kav"), ("MW_kDa", "MW (kDa)"),
             ("height_AU", "Height (AU)"), ("prominence_AU", "Prominence (AU)"), ("fwhm_ml", "Width at half prominence (ml)"),
             ("start_ml", "Start (ml)"), ("end_ml", "End (ml)"), ("area_AU_ml", "Area (AU*ml)"), ("fraction", "Fraction")]


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return "" if np.isnan(v) else f"{v:.6g}"
    return str(v)


def default_dir(ws: Workspace) -> str:
    e = ws.active_entry()
    return os.path.join(os.path.dirname(e.run.path), "Processed_data_and_plots") if e else os.path.expanduser("~")


def write_processed_csv(ws: Workspace, path: str) -> None:
    e = ws.active_entry()
    if e is None or e.result is None:
        raise ValueError("no processed run to save")
    from fplc_analysis import __version__
    s = ws.settings
    cal = ws.calibration
    rows = ws.peak_rows()
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Parameter", "Value"])
        w.writerow(["Run file", os.path.basename(e.run.path)])
        for k, v in e.run.metadata.items():
            w.writerow([k, v])
        for k, v in e.run.notes.items():
            w.writerow([k, " ".join(str(v).split())])
        w.writerow([])
        w.writerow(["Processing", f"fplc_analysis {__version__}"])
        w.writerow(["Absorbance source", e.run.au_source])
        w.writerow(["Smoothing window (ml)", s.smooth_ml])
        w.writerow(["Smoothing polynomial order", s.polyorder])
        w.writerow(["Baseline", s.baseline or "none"])
        if s.baseline == "asls":
            w.writerow(["AsLS lambda", s.asls_lam])
            w.writerow(["AsLS p", s.asls_p])
            w.writerow(["AsLS max_iter", s.asls_max_iter])
        w.writerow(["Min prominence (AU)", s.min_prominence])
        w.writerow(["Min spacing (ml)", s.min_distance_ml])
        if cal is not None:
            w.writerow([])
            w.writerow(["Calibration column", cal.column])
            w.writerow(["Calibration file", os.path.basename(ws.calibration_path) or "(not saved)"])
            w.writerow(["V0 (ml)", cal.V0_ml])
            w.writerow(["Vt (ml)", cal.Vt_ml])
            if cal.slope is not None:
                w.writerow(["Fit", f"log10(MW Da) = {cal.intercept:.4f} + ({cal.slope:.4f})*Kav"])
                w.writerow(["R squared", f"{cal.r_squared:.4f}"])
                w.writerow(["Standards", "; ".join(f"{st.name} {st.mw_kDa:g} kDa @ {st.Ve_ml:.3f} ml"
                                                    for st in cal.standards)])
        w.writerow([])
        w.writerow(["Peak table"])
        keys = [(k, h) for k, h in PEAK_KEYS if cal is not None or k not in ("Kav", "MW_kDa")]
        w.writerow([h for _, h in keys])
        for r in rows:
            w.writerow([_fmt(r.get(k)) for k, _ in keys])
        w.writerow([])
        w.writerow(["Trace"])
        peak_at = {int(i): n for n, i in enumerate(e.result.peak_index, start=1)}
        frac = set(int(i) for i in e.run.frac_mark_index)
        head = ["Eluate_Volume (ml)", "A280 (AU)", "A280 processed (AU)"]
        if s.baseline == "asls":
            head.append("Baseline (AU)")
        if cal is not None:
            head.append("Kav")
        head += ["Frac_Mark", "Peak"]
        w.writerow(head)
        kav = cal.kav(e.run.volume) if cal is not None else None
        for i in range(len(e.run.volume)):
            row = [_fmt(float(e.run.volume[i])), _fmt(float(e.run.au[i])), _fmt(float(e.result.smoothed[i]))]
            if s.baseline == "asls":
                row.append(_fmt(float(e.result.baseline[i])))
            if kav is not None:
                row.append(_fmt(float(kav[i])))
            row += ["1" if i in frac else "0", f"Peak_{peak_at[i]}" if i in peak_at else ""]
            w.writerow(row)


def write_png(plot_widget, path: str) -> None:
    from pyqtgraph.exporters import ImageExporter
    exp = ImageExporter(plot_widget.plotItem)
    exp.parameters()["width"] = 1600
    exp.export(path)
