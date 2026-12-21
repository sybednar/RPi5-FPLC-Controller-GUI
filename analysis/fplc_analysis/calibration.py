"""Size-exclusion column calibration: V0, Vt, Kav and molecular-weight estimates.

    Kav = (Ve - V0) / (Vt - V0)
    log10(MW in Da) = intercept + slope * Kav      (least-squares fit)

V0 (void volume) comes from a Blue Dextran run; Vt (total volume) is the
column's bed volume or a small-molecule marker. Calibrations are stored as
JSON files, one per column, so any run can be converted to MW later.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date

import numpy as np
import pandas as pd


@dataclass
class Standard:
    name: str
    mw_kDa: float
    Ve_ml: float


@dataclass
class ColumnCalibration:
    column: str
    V0_ml: float
    Vt_ml: float
    standards: list[Standard] = field(default_factory=list)
    intercept: float | None = None
    slope: float | None = None
    r_squared: float | None = None
    notes: str = ""
    created: str = field(default_factory=lambda: date.today().isoformat())

    def kav(self, Ve_ml):
        return (np.asarray(Ve_ml, dtype=float) - self.V0_ml) / (self.Vt_ml - self.V0_ml)

    def fit(self) -> "ColumnCalibration":
        if len(self.standards) < 2:
            raise ValueError("need at least two standards to fit")
        k = self.kav([s.Ve_ml for s in self.standards])
        y = np.log10(np.array([s.mw_kDa for s in self.standards]) * 1000.0)
        self.slope, self.intercept = (float(c) for c in np.polyfit(k, y, 1))
        pred = self.intercept + self.slope * k
        self.r_squared = float(1 - np.sum((y - pred) ** 2) / np.sum((y - y.mean()) ** 2))
        return self

    def mw_kDa(self, Ve_ml):
        """Estimated MW (kDa) for elution volume(s). Outside V0..Vt gives NaN."""
        if self.slope is None:
            raise ValueError("calibration not fitted yet: call fit()")
        k = self.kav(Ve_ml)
        mw = 10 ** (self.intercept + self.slope * k) / 1000.0
        return np.where((k >= 0) & (k <= 1), mw, np.nan)

    def table(self) -> pd.DataFrame:
        k = self.kav([s.Ve_ml for s in self.standards])
        fit = self.mw_kDa([s.Ve_ml for s in self.standards])
        mw = np.array([s.mw_kDa for s in self.standards])
        return pd.DataFrame({"standard": [s.name for s in self.standards], "MW_kDa": mw,
                             "Ve_ml": [s.Ve_ml for s in self.standards], "Kav": k,
                             "fit_MW_kDa": fit, "error_pct": (fit / mw - 1) * 100})

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls, path: str) -> "ColumnCalibration":
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["standards"] = [Standard(**s) for s in d.get("standards", [])]
        return cls(**d)


def void_volume(peaks: pd.DataFrame) -> float:
    """V0 from a Blue Dextran run's peak table: the apex of its most prominent peak."""
    if peaks.empty:
        raise ValueError("no peaks found in the void-volume run")
    return float(peaks.loc[peaks["prominence_AU"].idxmax(), "Ve_ml"])


def match_standards(peaks: pd.DataFrame, names: list[str], mw_kDa: list[float],
                    Vt_ml: float | None = None) -> list[Standard]:
    """Pair standards with peaks in elution order (largest MW first).

    Peaks past Vt are ignored. Raises if the counts differ, so a missing or
    extra peak is never silently mis-assigned."""
    order = np.argsort(-np.asarray(mw_kDa, dtype=float))
    pk = peaks if Vt_ml is None else peaks[peaks["Ve_ml"] < Vt_ml]
    pk = pk.sort_values("Ve_ml")
    if len(pk) != len(names):
        raise ValueError(f"{len(pk)} peaks found for {len(names)} standards; "
                         "adjust the peak settings or assign peaks by hand")
    return [Standard(names[i], float(mw_kDa[i]), float(ve)) for i, ve in zip(order, pk["Ve_ml"])]
