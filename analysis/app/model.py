"""What the window is working on: the loaded runs, the peak settings and the
column calibration. No screen code here, so it can be tested on its own."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from fplc_analysis import ColumnCalibration, Result, Run, Settings, analyse, load_run

from .theme import run_colour


@dataclass
class RunEntry:
    run: Run
    colour: str
    visible: bool = True
    scale_to_max: bool = False
    result: Result | None = None
    error: str = ""

    @property
    def label(self) -> str:
        return self.run.name


@dataclass
class Workspace:
    runs: list[RunEntry] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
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

    # ---- processing -------------------------------------------------------
    def _analyse(self, entry: RunEntry) -> None:
        try:
            entry.result = analyse(entry.run, self.settings)
            entry.error = ""
        except Exception as e:  # keep the run listed; show why it failed
            entry.result = None
            entry.error = f"{type(e).__name__}: {e}"

    def reanalyse(self) -> None:
        for e in self.runs:
            self._analyse(e)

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

    def peak_rows(self) -> list[dict]:
        """Peak table of the active run, with Kav and MW when calibrated."""
        e = self.active_entry()
        if e is None or e.result is None:
            return []
        rows = e.result.peaks.to_dict("records")
        if self.calibration is not None and rows:
            ve = np.array([r["Ve_ml"] for r in rows])
            kav = self.calibration.kav(ve)
            mw = self.calibration.mw_kDa(ve) if self.calibration.slope is not None else np.full(len(ve), np.nan)
            for r, k, m in zip(rows, kav, mw):
                r["Kav"], r["MW_kDa"] = float(k), float(m)
        return rows
