"""Read FPLC_GUI run files.

An FPLC_GUI run is a CSV with one row per ADC sample. The first data row also
carries the run's metadata (column type, AUFS, UV monitor, flow rate ...).
A row of blanks (NaN) marks a step boundary in multi-step runs; those rows are
kept as gaps here, never filled with invented values.

Absorbance: FPLC_GUI clamps the logged "Chan1_AU280 (AU)" column at 0.001 AU,
so everything below zero is lost. When the raw voltage and the full-scale
settings are present, Run.au is rebuilt from the voltage instead:
    AU = volt * AUFS / full_scale_volts
which is the same formula FPLC_GUI uses, without the clamp.
"""
from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

COL_TIME = "Elapsed_Time (sec)"
COL_VOLUME = "Eluate_Volume (ml)"
COL_FRAC = "Frac_Mark"
COL_VOLT = "Chan1 (volt)"
COL_AU = "Chan1_AU280 (AU)"
COL_PUMPB = "PumpB_percent"

METADATA_COLUMNS = [
    "RUN_VOLUME (ml)", "Year/Date/Time", "Column_type", "AUFS_setting",
    "UV_monitor", "UV_monitor_FS_value (Volts)", "Flowrate (ml/min)",
]


@dataclass
class Run:
    """One chromatography run, ready for analysis."""
    path: str
    volume: np.ndarray            # ml, NaN at step-boundary gaps
    au: np.ndarray                # A280 in AU (unclamped when possible), NaN at gaps
    au_source: str                # "voltage" or "logged column (clamped at 0.001)"
    frac_mark_index: np.ndarray   # row indices where a new fraction starts
    pumpB_percent: np.ndarray | None
    metadata: dict
    notes: dict = field(default_factory=dict)
    data: pd.DataFrame | None = None   # the full table as read
    injection_ml: float = 0.0          # run volume at injection, already subtracted from `volume`

    @property
    def name(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def points_per_ml(self) -> float:
        # average sampling density (rows per ml) over the finite parts of the run
        v = self.volume[np.isfinite(self.volume)]
        span = float(v.max() - v.min()) if len(v) > 1 else 0.0
        if span <= 0:
            raise ValueError(f"{self.path}: eluate volume does not increase")
        return (len(v) - 1) / span

    def fraction_at(self, index: int, delay_ml: float = 0.0) -> int | None:
        """Fraction number (1, 2, ...) whose tube receives the liquid that passed
        the detector at row `index`. That liquid reaches the collector delay_ml
        later, so it lands in the tube that was in place at volume + delay."""
        if len(self.frac_mark_index) == 0 or not np.isfinite(self.volume[index]):
            return None
        marks = self.volume[self.frac_mark_index]
        n = int(np.searchsorted(marks, self.volume[index] + delay_ml, side="right"))
        return n if n > 0 else None


def _metadata(df: pd.DataFrame) -> dict:
    meta = {}
    for col in METADATA_COLUMNS:
        if col in df.columns:
            vals = df[col].dropna()
            if len(vals):
                v = vals.iloc[0]
                meta[col] = v.item() if hasattr(v, "item") else v
    return meta


def read_run_notes(csv_path: str) -> dict:
    """Read <run>_run_notes.csv next to the run file, if it exists."""
    base = os.path.splitext(csv_path)[0]
    notes_path = base + "_run_notes.csv"
    notes = {}
    if os.path.exists(notes_path):
        with open(notes_path, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            next(reader, None)
            for row in reader:
                if len(row) >= 2 and row[0]:
                    notes[row[0]] = row[1]
    return notes


_STEP = re.compile(r"Step\s+\d+:.*?System Valve:\s*(\w+).*?Run Volume \(ml\):\s*([0-9.]+)")


def injection_volume(notes: dict) -> float:
    """Run volume (ml) pumped before the first INJECT step, from the method in the run
    notes. FPLC_GUI counts volume from the start of the run, but elution volumes are
    counted from injection (as in every calibration), so this is subtracted on loading.
    0 when the method starts with INJECT, has no INJECT step, or is not in the notes."""
    text = "\n".join(str(v) for v in notes.values() if "Run Method" in str(v))
    before = 0.0
    for valve, vol in _STEP.findall(text):
        if valve.upper() == "INJECT":
            return before
        before += float(vol)
    return 0.0


def _drop_double_marks(idx: np.ndarray, volume: np.ndarray, fraction: float = 0.2) -> np.ndarray:
    """Drop a fraction mark that follows the previous one by less than 20 % of the
    usual fraction size: the same tube change logged twice (seen in some runs,
    two marks a few µl apart). The first mark of each pair is kept."""
    if len(idx) < 3:
        return idx
    v = volume[idx]
    spacing = np.nanmedian(np.diff(v))
    if not np.isfinite(spacing) or spacing <= 0:
        return idx
    keep = [0]
    for i in range(1, len(idx)):
        if v[i] - v[keep[-1]] >= fraction * spacing:
            keep.append(i)
    return idx[keep]


def load_run(csv_path: str, use_voltage: bool = True) -> Run:
    """Load an FPLC_GUI run CSV (and its run notes, if present)."""
    df = pd.read_csv(csv_path)
    if COL_VOLUME not in df.columns:
        raise ValueError(f"{csv_path}: no '{COL_VOLUME}' column; not an FPLC_GUI run file")
    meta = _metadata(df)
    volume = df[COL_VOLUME].to_numpy(dtype=float)

    au, source = None, ""
    aufs = meta.get("AUFS_setting")
    fs_v = meta.get("UV_monitor_FS_value (Volts)")
    if use_voltage and COL_VOLT in df.columns and aufs and fs_v:
        au = df[COL_VOLT].to_numpy(dtype=float) * float(aufs) / float(fs_v)
        source = "voltage"
    elif COL_AU in df.columns:
        au = df[COL_AU].to_numpy(dtype=float)
        source = "logged column (clamped at 0.001)"
    else:
        raise ValueError(f"{csv_path}: no absorbance or voltage column")

    frac = np.flatnonzero(df[COL_FRAC].to_numpy() == 1.0) if COL_FRAC in df.columns else np.array([], int)
    frac = _drop_double_marks(frac, volume)
    pumpB = df[COL_PUMPB].to_numpy(dtype=float) if COL_PUMPB in df.columns else None

    notes = read_run_notes(csv_path)
    injection = injection_volume(notes)
    if injection:
        volume = volume - injection        # elution volume from injection

    return Run(path=csv_path, volume=volume, au=au, au_source=source,
               frac_mark_index=frac, pumpB_percent=pumpB, metadata=meta,
               notes=notes, data=df, injection_ml=injection)
