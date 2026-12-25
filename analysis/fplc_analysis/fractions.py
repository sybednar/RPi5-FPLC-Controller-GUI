"""What went into each fraction tube, and how much protein.

The fraction collector sits downstream of the UV flow cell, so liquid that
passes the detector at volume V reaches the tube at V + delay. A fraction mark
recorded at volume m (the tube change) therefore separates the parts of the
trace before and after m - delay.

Protein amounts use Beer-Lambert with the monitor's measured response:

    A280 (FPLC) = response_factor x E x path_cm x c(mg/ml)

where E is the protein's absorbance at 1 mg/ml over 1 cm ("Abs 0.1%") and
response_factor corrects the monitor against a spectrophotometer (0.76 for the
lab's UV-M II with its 0.5 cm cell, BSA, 23 Dec 2026). A fraction's mass is
the area under its slice of the trace (AU*ml) divided by that same product.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .io import Run

_trapz = getattr(np, "trapezoid", None) or np.trapz


@dataclass
class FractionSettings:
    delay_ml: float = 0.212          # UV cell -> collector outlet, measured 23 Dec 2026
    path_cm: float = 0.5             # UV-M II flow cell
    response_factor: float = 0.76    # UV-M II against spectrophotometer, BSA, 23 Dec 2026
    abs_01pct: float | None = None   # E: A280 of 1 mg/ml, 1 cm; None = no concentrations

    def as_dict(self) -> dict:
        return dict(self.__dict__)

    @property
    def au_per_mg_ml(self) -> float | None:
        if not self.abs_01pct:
            return None
        return self.response_factor * self.abs_01pct * self.path_cm


def _area(x: np.ndarray, y: np.ndarray) -> float:
    ok = np.isfinite(x) & np.isfinite(y)
    return float(_trapz(y[ok], x[ok])) if ok.sum() > 1 else 0.0


def baseline_offset(run: Run, trace: np.ndarray, peaks: pd.DataFrame | None = None) -> float:
    """Level of the trace before anything elutes (median before the first peak's
    start, else over the first 10 % of the run). Subtracted before amounts are
    worked out, so a small detector offset is not counted as protein."""
    v = run.volume
    ok = np.isfinite(v) & np.isfinite(trace)
    if peaks is not None and not peaks.empty:
        m = ok & (v < float(peaks["start_ml"].min()))
    else:
        m = ok & (v < np.nanmin(v) + 0.1 * (np.nanmax(v) - np.nanmin(v)))
    return float(np.median(trace[m])) if m.sum() > 20 else 0.0


def fraction_table(run: Run, trace: np.ndarray, peaks: pd.DataFrame | None = None,
                   settings: FractionSettings | None = None, offset: float = 0.0) -> pd.DataFrame:
    """One row per tube: its slice of the trace (shifted by the delay), mean A280,
    area, and protein concentration and mass when E is given. `offset` is
    subtracted from the trace first (see baseline_offset)."""
    s = settings or FractionSettings()
    v = run.volume
    trace = np.asarray(trace, dtype=float) - offset
    marks = v[run.frac_mark_index] if len(run.frac_mark_index) else np.array([])
    marks = marks[np.isfinite(marks)]
    vmax = float(np.nanmax(v))
    cols = ["fraction", "start_ml", "end_ml", "mean_AU", "area_AU_ml", "mg_ml", "ug", "peak"]
    if len(marks) == 0:
        return pd.DataFrame(columns=cols)
    # tube k collects the trace between consecutive marks, shifted back by the delay
    edges = np.r_[marks, vmax + s.delay_ml] - s.delay_ml
    edges[0] = max(edges[0], float(np.nanmin(v)))     # nothing was pumped before the run started
    k = s.au_per_mg_ml
    rows = []
    for i in range(len(marks)):
        a, b = edges[i], edges[i + 1]
        m = (v >= a) & (v < b)
        if not m.any():
            continue
        y = trace[m]
        area = _area(v[m], y)
        mean = float(np.nanmean(y)) if np.isfinite(y).any() else np.nan
        peak = ""
        if peaks is not None and not peaks.empty:
            inside = peaks[(peaks["Ve_ml"] >= a) & (peaks["Ve_ml"] < b)]
            if not inside.empty:
                peak = ",".join(str(int(p)) for p in inside["peak"])
        rows.append({"fraction": i + 1, "start_ml": float(a), "end_ml": float(b), "mean_AU": mean,
                     "area_AU_ml": area,
                     "mg_ml": mean / k if k else np.nan,
                     "ug": 1000.0 * area / k if k else np.nan,
                     "peak": peak})
    return pd.DataFrame(rows, columns=cols)


def peak_amounts(peaks: pd.DataFrame, settings: FractionSettings | None = None) -> pd.Series:
    """Mass (µg) in each peak, from its area above the drop line, when E is given."""
    s = settings or FractionSettings()
    k = s.au_per_mg_ml
    if peaks is None or peaks.empty or not k:
        return pd.Series(dtype=float)
    return 1000.0 * peaks["area_AU_ml"] / k
