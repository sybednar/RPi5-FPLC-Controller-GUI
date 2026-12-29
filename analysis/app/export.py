"""Save the active run's processed data, peak table and plot."""
from __future__ import annotations

import csv
import os

import numpy as np

from .model import Workspace

PEAK_KEYS = [("peak", "Peak"), ("Ve_ml", "Ve (ml)"), ("Kav", "Kav"), ("MW_kDa", "MW (kDa)"),
             ("Rs_nm", "Stokes radius (nm)"), ("S", "S (s20w)"), ("M_SM_kDa", "Siegel-Monty mass (kDa)"),
             ("f_fmin", "f/fmin"),
             ("height_AU", "Height (AU)"), ("prominence_AU", "Prominence (AU)"), ("fwhm_ml", "Width at half prominence (ml)"),
             ("start_ml", "Start (ml)"), ("end_ml", "End (ml)"), ("area_AU_ml", "Area (AU*ml)"), ("ug", "Protein (ug)"),
             ("fraction", "Fraction"), ("note", "Note")]
CAL_KEYS = {"Kav", "MW_kDa", "Rs_nm", "S", "M_SM_kDa", "f_fmin"}
FRACTION_KEYS = [("fraction", "Tube"), ("start_ml", "Start (ml)"), ("end_ml", "End (ml)"), ("mean_AU", "Mean A280 (AU)"),
                 ("area_AU_ml", "Area (AU*ml)"), ("mg_ml", "mg/ml"), ("ug", "ug"), ("peak", "Peak")]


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
        w.writerow(["Injection at run volume (ml)", f"{e.run.injection_ml:g}"])
        w.writerow(["Volumes in this file: 0 ml =", e.run.zero_label()])
        w.writerow(["Run volume taken as 0 (ml)", f"{e.run.zero_ml:g}"])
        for st in e.run.steps:
            w.writerow([f"Method step {st['step']}",
                        f"{st['valve']}, {st['mode']}"
                        + (f" {st['b_min']:g}-{st['b_max']:g} % B" if st['mode'].lower().startswith('grad') else "")
                        + f", run volume {st['start']:g}-{st['end']:g} ml"
                        + (", UV on" if st['uv'] else ", UV off") + (", recorded" if st['recorded'] else "")])
        w.writerow(["Peaks listed from steps", "all" if not e.peak_steps else ", ".join(map(str, e.peak_steps))])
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
            if cal.fitted:
                terms = " + ".join(f"({c:.5g})*Kav^{len(cal.coeffs) - 1 - i}" for i, c in enumerate(cal.coeffs))
                w.writerow(["Fit", f"{cal.fit_type}: log10(MW Da) = {terms}"])
                w.writerow(["R squared", f"{cal.r_squared:.4f}"])
                w.writerow(["Kav range of standards", f"{cal.kav_min:.3f} to {cal.kav_max:.3f} (MW not given outside)"])
                if cal.rs_coeffs is not None:
                    w.writerow(["Rs fit", f"{cal.rs_fit_type}: a={cal.rs_coeffs[0]:.5g}, b={cal.rs_coeffs[1]:.5g}"
                                + (f", R squared {cal.rs_r_squared:.4f}" if cal.rs_r_squared is not None else "")])
                w.writerow(["Standards", "; ".join(
                    f"{st.name} {st.mw_kDa:g} kDa @ {st.Ve_ml:.3f} ml" + (f" ({st.run})" if st.run else "")
                    for st in cal.standards)])
            for k, v in (cal.conditions or {}).items():
                w.writerow([f"Calibration {k}", "; ".join(map(str, v)) if isinstance(v, list) else v])
            if cal.notes:
                w.writerow(["Calibration notes", cal.notes])
        fs = ws.fractions
        w.writerow([])
        w.writerow(["Delay volume UV to collector (ml)", fs.delay_ml])
        w.writerow(["Flow cell path (cm)", fs.path_cm])
        w.writerow(["UV response factor", fs.response_factor])
        w.writerow(["E (Abs 0.1%)", e.abs_01pct if e.abs_01pct else "(not set)"])
        for msg in ws.warnings():
            w.writerow(["Warning", msg])
        w.writerow([])
        w.writerow(["Peak table"])
        keys = [(k, h) for k, h in PEAK_KEYS if cal is not None or k not in CAL_KEYS]
        w.writerow([h for _, h in keys])
        for r in rows:
            w.writerow([_fmt(r.get(k)) for k, _ in keys])
        frac = ws.fraction_rows()
        if not frac.empty:
            w.writerow([])
            w.writerow(["Fraction table (tube edges shifted back by the delay volume)"])
            w.writerow([h for _, h in FRACTION_KEYS])
            for r in frac.to_dict("records"):
                w.writerow([_fmt(r.get(k)) for k, _ in FRACTION_KEYS])
        w.writerow([])
        w.writerow(["Trace"])
        peak_at = {int(i): n for n, i in enumerate(e.result.peak_index, start=1)}
        marks = set(int(i) for i in e.run.frac_mark_index)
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
            row += ["1" if i in marks else "0", f"Peak_{peak_at[i]}" if i in peak_at else ""]
            w.writerow(row)


def write_png(plot_widget, path: str) -> None:
    from pyqtgraph.exporters import ImageExporter
    exp = ImageExporter(plot_widget.plotItem)
    exp.parameters()["width"] = 1600
    exp.export(path)
