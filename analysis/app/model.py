"""What the window is working on: the loaded runs (with their calibration roles),
the peak and fraction settings and the column calibration. No screen code here,
so it can be tested on its own."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from fplc_analysis import (ColumnCalibration, FractionSettings, Result, Run, Settings, analyse,
                           baseline_offset, fraction_table, frictional_ratio, limit_to_steps, load_run,
                           siegel_monty_mass)

from .theme import run_colour

ROLES = ("", "void", "standards")   # shown as —, Void (Blue Dextran), Standards


def default_peak_steps(run: Run) -> tuple | None:
    """Peaks are listed from the injection on: recorded steps that start at or after the
    first INJECT step (an equilibration step recorded before it is shown but not
    searched). None (all steps) when there is no INJECT step or nothing before it."""
    rec = [s for s in run.steps if s["recorded"]]
    inject = next((s for s in run.steps if s["valve"] == "INJECT"), None)
    if not rec or inject is None:
        return None
    later = tuple(s["step"] for s in rec if s["step"] >= inject["step"])
    return later if later and len(later) < len(rec) else None


@dataclass
class RunEntry:
    run: Run
    colour: str
    visible: bool = True
    scale_to_max: bool = False
    role: str = ""                                  # "", "void" or "standards"
    abs_01pct: float | None = None                  # E of the protein in this run, for amounts
    s_values: dict = field(default_factory=dict)    # S (s20,w) typed in per peak, keyed by Ve rounded to 0.01 ml
    peak_steps: tuple | None = None                 # 0.3 - method steps whose peaks are listed (None: all)
    manual_ml: float = 0.0                          # 0.3 - for zero "manual": ml after injection at run start
    result: Result | None = None
    error: str = ""

    @property
    def label(self) -> str:
        return self.run.name


@dataclass
class Workspace:
    runs: list[RunEntry] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
    fractions: FractionSettings = field(default_factory=FractionSettings)
    calibration: ColumnCalibration | None = None
    calibration_path: str = ""
    active: int = -1

    # ---- runs -------------------------------------------------------------
    def add_run(self, path: str) -> RunEntry:
        for e in self.runs:                       # opening the same file twice does nothing
            if e.run.path == path:
                return e
        used = {e.colour for e in self.runs}
        colour = next((run_colour(i) for i in range(64) if run_colour(i) not in used), run_colour(len(self.runs)))
        entry = RunEntry(run=load_run(path), colour=colour)
        entry.peak_steps = default_peak_steps(entry.run)
        name = entry.label.lower()
        if "bludex" in name or "blue" in name or "dextran" in name:
            entry.role = "void"                   # a guess from the sample name; can be changed
        self.runs.append(entry)
        self._analyse(entry)
        if self.active < 0:
            self.active = len(self.runs) - 1
        return entry

    def remove_run(self, index: int) -> None:
        del self.runs[index]
        if not self.runs:
            self.active = -1
        elif self.active >= len(self.runs) or self.active == index:
            self.active = 0
        elif self.active > index:
            self.active -= 1

    def active_entry(self) -> RunEntry | None:
        return self.runs[self.active] if 0 <= self.active < len(self.runs) else None

    def runs_with_role(self, role: str) -> list[RunEntry]:
        return [e for e in self.runs if e.role == role and e.result is not None]

    # ---- processing -------------------------------------------------------
    def _analyse(self, entry: RunEntry) -> None:
        self.settings.delay_ml = self.fractions.delay_ml
        try:
            entry.result = limit_to_steps(analyse(entry.run, self.settings), entry.peak_steps)
            entry.error = ""
        except Exception as e:  # keep the run listed; show why it failed
            entry.result = None
            entry.error = f"{type(e).__name__}: {e}"

    def reanalyse(self) -> None:
        for e in self.runs:
            self._analyse(e)

    # ---- 0.3: zero point and steps -----------------------------------------
    def set_zero(self, entry: RunEntry, mode: str, step: int | None = None, manual_ml: float | None = None) -> None:
        if manual_ml is not None:
            entry.manual_ml = float(manual_ml)
        entry.run.set_zero(mode, step, entry.manual_ml)
        self._analyse(entry)

    def set_peak_steps(self, entry: RunEntry, steps) -> None:
        entry.peak_steps = tuple(steps) if steps else None
        self._analyse(entry)

    # ---- plotting helpers -------------------------------------------------
    def x_values(self, entry: RunEntry, axis: str) -> np.ndarray:
        v = entry.run.volume
        if axis == "kav" and self.calibration is not None:
            return self.calibration.kav(v)
        return v

    def y_values(self, entry: RunEntry) -> np.ndarray:
        y = entry.result.smoothed if entry.result is not None else entry.run.au
        if entry.scale_to_max:
            top = np.nanmax(y) if np.isfinite(y).any() else 0
            if top > 0:
                y = y / top
        return y

    # ---- tables -----------------------------------------------------------
    def peak_rows(self, entry: RunEntry | None = None) -> list[dict]:
        """Peak table of a run (default: the active one), with Kav, MW and Rs when
        calibrated, Siegel-Monty mass where an S value was typed in, and µg
        when E is set for the run."""
        e = entry or self.active_entry()
        if e is None or e.result is None:
            return []
        rows = e.result.peaks.to_dict("records")
        if not rows:
            return rows
        ve = np.array([r["Ve_ml"] for r in rows])
        cal = self.calibration
        if cal is not None:
            kav = cal.kav(ve)
            mw = cal.mw_kDa(ve) if cal.fitted else np.full(len(ve), np.nan)
            rs = cal.rs_nm(ve) if cal.fitted else np.full(len(ve), np.nan)
            inside = cal.in_range(ve) if cal.fitted else np.zeros(len(ve), bool)
            for r, k, m, s, ok in zip(rows, kav, mw, rs, inside):
                r["Kav"], r["MW_kDa"], r["Rs_nm"] = float(k), float(m), float(s)
                r["in_range"] = bool(ok)
        fs = FractionSettings(**{**self.fractions.as_dict(), "abs_01pct": e.abs_01pct})
        for r in rows:
            s_val = e.s_values.get(round(r["Ve_ml"], 2))
            r["S"] = s_val
            rs = r.get("Rs_nm", np.nan)
            if s_val and np.isfinite(rs):
                m_sm = siegel_monty_mass(rs, s_val)
                r["M_SM_kDa"] = m_sm / 1000.0
                r["f_fmin"] = frictional_ratio(rs, m_sm)
            if fs.au_per_mg_ml:
                r["ug"] = 1000.0 * r["area_AU_ml"] / fs.au_per_mg_ml
            notes = []
            if r.get("flat_top"):
                notes.append("flat top")
            if cal is not None and cal.fitted and not r.get("in_range", True):
                notes.append("outside calibration")
            r["note"] = ", ".join(notes)
        return rows

    def fraction_rows(self, entry: RunEntry | None = None) -> pd.DataFrame:
        e = entry or self.active_entry()
        if e is None or e.result is None:
            return pd.DataFrame()
        fs = FractionSettings(**{**self.fractions.as_dict(), "abs_01pct": e.abs_01pct})
        off = 0.0 if self.settings.baseline == "asls" else baseline_offset(e.run, e.result.smoothed, e.result.peaks)
        return fraction_table(e.run, e.result.smoothed, e.result.peaks, fs, offset=off)

    def warnings(self, entry: RunEntry | None = None) -> list[str]:
        e = entry or self.active_entry()
        if e is None or e.result is None:
            return []
        out = []
        if self.calibration is not None:
            out += self.calibration.check_run(e.run.metadata)
        n_flat = int(e.result.peaks["flat_top"].sum()) if "flat_top" in e.result.peaks else 0
        if n_flat:
            out.append(f"{n_flat} peak(s) with a flat top: signal hit a limit, apex volume unreliable")
        return out
