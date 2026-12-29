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
COL_STEP = "Step"                                   # FPLC_GUI 0.7.3 and later
COL_STEP_START = "Step_Start_Volume (ml)"

# zero point of the volume scale
ZERO_INJECTION, ZERO_RUN, ZERO_STEP, ZERO_MANUAL = "injection", "run", "step", "manual"
# columns whose runs are eluted by a gradient: their natural zero is the gradient start
GRADIENT_COLUMNS = ("mono q", "mono s", "his trap", "histrap")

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
    injection_ml: float = 0.0          # run volume at the first INJECT step (0 if none)
    # 0.3 - the method's steps, on the run's own volume scale (from the start of the run):
    # dicts with step, valve, mode, start, end, uv, frac, b_min, b_max, recorded
    steps: list = field(default_factory=list)
    volume_run: np.ndarray | None = None   # volume from the start of the run, as recorded
    step_of_row: np.ndarray | None = None  # step number of each row (NaN at gaps / unknown)
    zero_mode: str = ZERO_INJECTION        # what `volume` counts from (see set_zero)
    zero_step: int | None = None
    zero_ml: float = 0.0                   # run volume taken as 0

    def set_zero(self, mode: str, step: int | None = None, manual_ml: float = 0.0) -> None:
        """Choose what `volume` counts from:
        "run"       - the start of the run (as FPLC_GUI shows it)
        "injection" - the start of the first INJECT step (gel filtration; start of the
                      run when the method has no INJECT step)
        "step"      - the start of step `step` (e.g. the gradient of an ion exchange run)
        "manual"    - this run started `manual_ml` after the injection (injection and
                      elution recorded as separate runs)"""
        if mode == ZERO_STEP:
            st = next((s for s in self.steps if s["step"] == step), None)
            zero = st["start"] if st else 0.0
        elif mode == ZERO_MANUAL:
            zero = -float(manual_ml)
        elif mode == ZERO_INJECTION:
            zero = self.injection_ml
        else:
            mode, zero = ZERO_RUN, 0.0
        self.zero_mode, self.zero_step, self.zero_ml = mode, (step if mode == ZERO_STEP else None), zero
        self.volume = self.volume_run - zero

    def zero_label(self) -> str:
        if self.zero_mode == ZERO_STEP:
            st = next((s for s in self.steps if s["step"] == self.zero_step), None)
            return f"start of step {self.zero_step}" + (f" ({step_name(st)})" if st else "")
        if self.zero_mode == ZERO_MANUAL:
            return f"injection, {-self.zero_ml:g} ml before this run started"
        if self.zero_mode == ZERO_INJECTION and self.injection_ml:
            return f"injection ({self.injection_ml:g} ml into the run)"
        return "start of the run" + (" (= injection)" if self.zero_mode == ZERO_INJECTION else "")

    def default_zero(self) -> tuple[str, int | None]:
        """Gel filtration and other columns: the injection. Ion exchange and nickel
        columns (Mono Q/S, His Trap): the start of the first gradient step, if any."""
        col = str(self.metadata.get("Column_type", "")).lower()
        if any(c in col for c in GRADIENT_COLUMNS):
            grad = next((s for s in self.steps if s["mode"].lower().startswith("grad")), None)
            if grad is not None:
                return ZERO_STEP, grad["step"]
        return ZERO_INJECTION, None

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


def step_name(st: dict) -> str:
    name = f"{st['valve']}"
    if st["mode"].lower().startswith("grad"):
        name += f" gradient {st['b_min']:g}-{st['b_max']:g} % B"
    return name


_STEP_BLOCK = re.compile(r"Step\s+(\d+):(.*?)(?=Step\s+\d+:|$)", re.S)


def _field(body: str, name: str, default: str = "") -> str:
    m = re.search(re.escape(name) + r":\s*([^,\n]+)", body)
    return m.group(1).strip() if m else default


def method_steps(notes: dict) -> list:
    """All steps of the method saved in the run notes (UV-off steps too), on the
    run's own volume scale. [] when the notes hold no method."""
    text = "\n".join(str(v) for v in notes.values() if "Run Method" in str(v))
    steps, start = [], 0.0
    for num, body in _STEP_BLOCK.findall(text):
        try:
            vol = float(_field(body, "Run Volume (ml)", "0"))
        except ValueError:
            vol = 0.0
        grad = re.search(r"'Min':\s*([0-9.]+),\s*'Max':\s*([0-9.]+)", body)
        steps.append(dict(step=int(num), valve=_field(body, "System Valve").upper(),
                          mode=_field(body, "Pump Mode", "Isocratic"),
                          start=start, end=start + vol,
                          uv=_field(body, "Monitor", "UV_OFF") == "UV_ON",
                          frac=_field(body, "Frac Collect", "OFF") == "ON",
                          b_min=float(grad.group(1)) if grad else 0.0,
                          b_max=float(grad.group(2)) if grad else 0.0,
                          recorded=False))
        start += vol
    return steps


def _steps_and_rows(df: pd.DataFrame, volume: np.ndarray, notes: dict):
    """The method's steps and the step of every row. FPLC_GUI 0.7.3+ writes the step of
    each row (Step, Valve, Pump_Mode, Step_Start_Volume); older runs are matched to the
    method in their notes by volume."""
    steps = method_steps(notes)
    by_num = {s["step"]: s for s in steps}
    rows = np.full(len(volume), np.nan)
    if COL_STEP in df.columns:
        rows = pd.to_numeric(df[COL_STEP], errors="coerce").to_numpy(dtype=float)
        for num in sorted({int(n) for n in rows[np.isfinite(rows)]}):
            sel = rows == num
            start = pd.to_numeric(df.loc[sel, COL_STEP_START], errors="coerce").dropna() \
                if COL_STEP_START in df.columns else pd.Series(dtype=float)
            st = by_num.get(num)
            if st is None:                       # no notes: build the step from the rows
                first = df.loc[sel].iloc[0]
                st = dict(step=num, valve=str(first.get("Valve", "")).upper(),
                          mode=str(first.get("Pump_Mode", "Isocratic")),
                          start=float(start.iloc[0]) if len(start) else float(np.nanmin(volume[sel])),
                          end=float(np.nanmax(volume[sel])), uv=True, frac=False, b_min=0.0, b_max=0.0,
                          recorded=False)
                steps.append(st)
                by_num[num] = st
            elif len(start):
                st["start"] = float(start.iloc[0])   # where it really began
            st["recorded"] = True
        steps.sort(key=lambda s: s["step"])
    elif steps:
        # rows exist only for steps with the UV monitor on: match them to those steps,
        # allowing a little overshoot at each end (pump volume counting is not exact)
        candidates = [st for st in steps if st["uv"]] or steps
        for st in candidates:
            tol = 0.02 * max(st["end"] - st["start"], 0.05)
            sel = (volume >= st["start"] - tol) & (volume <= st["end"] + tol) & np.isnan(rows)
            rows[sel] = st["step"]
            if sel.any():
                st["recorded"] = True
    return steps, rows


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
    steps, step_rows = _steps_and_rows(df, volume, notes)
    inject = next((s for s in steps if s["valve"] == "INJECT"), None)
    injection = inject["start"] if inject else injection_volume(notes)

    run = Run(path=csv_path, volume=volume.copy(), au=au, au_source=source,
              frac_mark_index=frac, pumpB_percent=pumpB, metadata=meta,
              notes=notes, data=df, injection_ml=float(injection),
              steps=steps, volume_run=volume, step_of_row=step_rows)
    mode, step = run.default_zero()
    run.set_zero(mode, step)            # volumes from injection (or gradient start), as before
    return run
