"""Baseline correction, smoothing and peak detection for FPLC_GUI runs.

All widths and distances are given in ml, not data points, so the same
settings mean the same thing whatever the sampling rate or flow rate.

Gaps (NaN rows at step boundaries) split the trace into segments; each
segment is processed on its own and the gaps stay NaN in every output.

A peak must stand out from the dips on either side of it by at least
`min_prominence` (AU). This, not a height threshold, is what separates real
peaks from ripples on a flat or sloping background.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.signal import find_peaks, peak_prominences, peak_widths, savgol_filter

from .io import Run

_trapz = getattr(np, "trapezoid", None) or np.trapz  # numpy 2 renamed trapz


@dataclass
class Settings:
    smooth_ml: float = 0.05        # Savitzky-Golay window, ml (0 = no smoothing)
    polyorder: int = 3             # Savitzky-Golay polynomial order
    baseline: str | None = None    # None or "asls"
    # AsLS lambda is per data point; FPLC_GUI logs ~1000 points/ml, where the old
    # GUI default (1e5) bends into the peaks. 1e11 keeps the baseline stiff over ml.
    asls_lam: float = 1e11
    asls_p: float = 0.001
    asls_max_iter: int = 10
    min_prominence: float = 0.003  # AU
    min_height: float | None = None  # AU above the processed baseline, optional
    min_distance_ml: float = 0.1   # ml between peak apexes
    max_bound_fwhm: float = 4.0    # how far (in FWHM) to look for a peak's start/end
    delay_ml: float = 0.212        # UV cell -> fraction collector, for each peak's fraction number

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Result:
    run: Run
    settings: Settings
    smoothed: np.ndarray     # processed trace (baseline removed if requested), NaN at gaps
    baseline: np.ndarray     # baseline that was removed (zeros if none), NaN at gaps
    peaks: pd.DataFrame      # one row per peak, see peak_table()
    peak_index: np.ndarray   # row index of each apex in the run


def segments(values: np.ndarray, min_len: int = 1) -> list[tuple[int, int]]:
    """(start, stop) index pairs of runs of finite values."""
    ok = np.isfinite(values)
    edges = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= min_len]


def _odd_window(n_points: float, polyorder: int) -> int:
    w = int(round(n_points))
    if w % 2 == 0:
        w += 1
    return max(w, polyorder + 2 + (polyorder % 2 == 0))


def _asls(y: np.ndarray, lam: float, p: float, max_iter: int) -> np.ndarray:
    try:
        from pybaselines.whittaker import asls
    except ImportError as e:
        raise ImportError("AsLS baseline needs the 'pybaselines' package: pip install pybaselines") from e
    base, _ = asls(y, lam=lam, p=p, max_iter=max_iter)
    return base


def process(run: Run, settings: Settings | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (processed trace, removed baseline), each NaN at gaps."""
    s = settings or Settings()
    y = run.au
    out = np.full_like(y, np.nan, dtype=float)
    base_all = np.full_like(y, np.nan, dtype=float)
    window = _odd_window(s.smooth_ml * run.points_per_ml, s.polyorder) if s.smooth_ml > 0 else 0
    for a, b in segments(y):
        seg = y[a:b].astype(float)
        if s.baseline == "asls" and len(seg) > 10:
            base = _asls(seg, s.asls_lam, s.asls_p, s.asls_max_iter)
        elif s.baseline in (None, "", "none"):
            base = np.zeros_like(seg)
        else:
            raise ValueError(f"unknown baseline method: {s.baseline!r}")
        corrected = seg - base
        if window and len(seg) > window:
            corrected = savgol_filter(corrected, window, s.polyorder)
        out[a:b] = corrected
        base_all[a:b] = base
    return out, base_all


def _bounds(y: np.ndarray, apexes: np.ndarray, fwhm_pts: np.ndarray, lo: int, hi: int,
            max_fwhm: float) -> list[tuple[int, int]]:
    """Start/end index of each peak: the valley between neighbouring peaks,
    or the lowest point within max_fwhm widths on an outer side."""
    out = []
    for i, p in enumerate(apexes):
        reach = int(max(3, max_fwhm * fwhm_pts[i]))
        left_lim = max(lo, p - reach, apexes[i - 1] if i > 0 else lo)
        right_lim = min(hi - 1, p + reach, apexes[i + 1] if i + 1 < len(apexes) else hi - 1)
        L = left_lim + int(np.argmin(y[left_lim:p + 1]))
        R = p + int(np.argmin(y[p:right_lim + 1]))
        out.append((L, R))
    return out


def _flat_top(run: Run, i0: int, i1: int, min_repeats: int = 10) -> bool:
    """True when the raw detector reading at the peak's maximum repeats exactly
    many times: the signal hit a hard limit (ADC or monitor output) and the
    true top, and its elution volume, are lost. Real peak tops in FPLC_GUI
    runs never repeat their maximum reading like this."""
    if run.data is None or "Chan1 (volt)" not in run.data.columns:
        return False
    raw = run.data["Chan1 (volt)"].to_numpy(dtype=float)[i0:i1 + 1]
    raw = raw[np.isfinite(raw)]
    if raw.size == 0:
        return False
    return int(np.sum(raw == raw.max())) >= min_repeats


def peak_table(run: Run, y: np.ndarray, settings: Settings | None = None) -> tuple[pd.DataFrame, np.ndarray]:
    """Find peaks in the processed trace `y` and describe each one."""
    s = settings or Settings()
    v = run.volume
    ppm = run.points_per_ml
    dist = max(1, int(round(s.min_distance_ml * ppm)))
    rows, all_idx = [], []
    for a, b in segments(y, min_len=5):
        seg = y[a:b]
        kw = dict(prominence=s.min_prominence, distance=dist)
        if s.min_height is not None:
            kw["height"] = s.min_height
        pk, _ = find_peaks(seg, **kw)
        if len(pk) == 0:
            continue
        prom = peak_prominences(seg, pk)[0]
        w, _, wl, wr = peak_widths(seg, pk, rel_height=0.5)
        bounds = _bounds(seg, pk, w, 0, len(seg), s.max_bound_fwhm)
        for j, p in enumerate(pk):
            L, R = bounds[j]
            xs, ys = v[a + L:a + R + 1], seg[L:R + 1]
            line = np.interp(xs, [xs[0], xs[-1]], [ys[0], ys[-1]])  # drop line between start and end
            area = float(_trapz(np.clip(ys - line, 0, None), xs)) if len(xs) > 1 else 0.0
            fwhm_ml = float(np.interp(a + wr[j], np.arange(len(v)), v) - np.interp(a + wl[j], np.arange(len(v)), v))
            rows.append(dict(Ve_ml=float(v[a + p]), height_AU=float(seg[p]), prominence_AU=float(prom[j]),
                             fwhm_ml=fwhm_ml, start_ml=float(xs[0]), end_ml=float(xs[-1]),
                             area_AU_ml=area, fraction=run.fraction_at(a + p, s.delay_ml),
                             flat_top=_flat_top(run, a + L, a + R)))
            all_idx.append(a + p)
    table = pd.DataFrame(rows, columns=["Ve_ml", "height_AU", "prominence_AU", "fwhm_ml",
                                        "start_ml", "end_ml", "area_AU_ml", "fraction", "flat_top"])
    table.insert(0, "peak", np.arange(1, len(table) + 1))
    return table, np.array(all_idx, dtype=int)


def limit_to_steps(result: Result, steps) -> Result:
    """Keep only the peaks whose apex lies in the given method steps (step numbers);
    `steps` None or empty keeps them all. Peaks are numbered again from 1."""
    run = result.run
    if not steps or run.step_of_row is None or len(result.peak_index) == 0:
        return result
    keep = np.isin(run.step_of_row[result.peak_index], list(steps))
    table = result.peaks[keep].reset_index(drop=True)
    table["peak"] = np.arange(1, len(table) + 1)
    return Result(run=run, settings=result.settings, smoothed=result.smoothed, baseline=result.baseline,
                  peaks=table, peak_index=result.peak_index[keep])


def analyse(run: Run, settings: Settings | None = None) -> Result:
    """Process a run and find its peaks."""
    s = settings or Settings()
    y, base = process(run, s)
    table, idx = peak_table(run, y, s)
    return Result(run=run, settings=s, smoothed=y, baseline=base, peaks=table, peak_index=idx)
