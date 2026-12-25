"""Size-exclusion column calibration: V0, Vt, Kav, molecular weight and Stokes radius.

    Kav = (Ve - V0) / (Vt - V0)
    log10(MW in Da) = polynomial in Kav (straight line or second order)
    Rs (nm)         = a + b*Kav           (linear)   or
                      a + b*erfcinv(Kav)  (Ackers 1967)

V0 (void volume) comes from a Blue Dextran run; Vt (total volume) is the
column's bed volume. Standards may come from several runs: each standard keeps
the V0 of its own day (Blue Dextran run of the same date), and a standard run
more than once enters the fit once, as the mean of its Kav values.

Molecular weight and Stokes radius are given only inside the Kav range covered
by the standards: a fit is not extrapolated.

Calibrations are stored as JSON files, one per column. Files written by
fplc_analysis 0.1 (straight line, one run) still load.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from datetime import date

import numpy as np
import pandas as pd

FIT_TYPES = ("linear", "quadratic")
RS_FIT_TYPES = ("linear", "ackers")
_EPS = 0.002   # Kav margin at the ends of the standards' range (about 0.03 ml on a 24 ml column)


@dataclass
class Standard:
    name: str
    mw_kDa: float
    Ve_ml: float
    run: str = ""                  # run the peak came from
    V0_ml: float | None = None     # V0 used for this standard (its day's Blue Dextran)
    rs_nm: float | None = None     # Stokes radius, for the Rs calibration


@dataclass
class ColumnCalibration:
    column: str
    V0_ml: float                   # V0 applied to samples (mean of the void runs)
    Vt_ml: float
    standards: list[Standard] = field(default_factory=list)
    fit_type: str = "linear"
    coeffs: list[float] | None = None          # log10(MW, Da) polynomial in Kav, highest power first
    intercept: float | None = None             # straight-line form, kept for 0.1 files
    slope: float | None = None
    r_squared: float | None = None
    kav_min: float | None = None               # range covered by the standards
    kav_max: float | None = None
    rs_fit_type: str | None = None
    rs_coeffs: list[float] | None = None       # Rs = rs_coeffs[0] + rs_coeffs[1]*x
    rs_r_squared: float | None = None
    conditions: dict = field(default_factory=dict)   # column type, flow, buffer, AUFS, runs
    notes: str = ""
    created: str = field(default_factory=lambda: date.today().isoformat())

    # ---- Kav --------------------------------------------------------------
    def kav(self, Ve_ml, V0_ml: float | None = None):
        v0 = self.V0_ml if V0_ml is None else V0_ml
        return (np.asarray(Ve_ml, dtype=float) - v0) / (self.Vt_ml - v0)

    def standard_kav(self, s: Standard) -> float:
        return float(self.kav(s.Ve_ml, s.V0_ml))

    def grouped(self) -> pd.DataFrame:
        """One row per standard: mean Kav (and SD, n) over the runs it was in."""
        if not self.standards:
            return pd.DataFrame(columns=["standard", "MW_kDa", "Kav", "Kav_sd", "n", "Ve_ml", "rs_nm"])
        rows = pd.DataFrame([{"standard": s.name, "MW_kDa": s.mw_kDa, "Kav": self.standard_kav(s),
                              "Ve_ml": s.Ve_ml, "rs_nm": np.nan if s.rs_nm is None else s.rs_nm}
                             for s in self.standards])
        g = rows.groupby(["standard", "MW_kDa"], sort=False).agg(
            Kav=("Kav", "mean"), Kav_sd=("Kav", "std"), n=("Kav", "size"),
            Ve_ml=("Ve_ml", "mean"), rs_nm=("rs_nm", "first")).reset_index()
        return g.sort_values("MW_kDa", ascending=False).reset_index(drop=True)

    # ---- fitting ----------------------------------------------------------
    def fit(self) -> "ColumnCalibration":
        if self.fit_type not in FIT_TYPES:
            raise ValueError(f"fit_type must be one of {FIT_TYPES}")
        g = self.grouped()
        need = 3 if self.fit_type == "quadratic" else 2
        if len(g) < need:
            raise ValueError(f"need at least {need} different standards for a {self.fit_type} fit")
        k = g["Kav"].to_numpy()
        y = np.log10(g["MW_kDa"].to_numpy() * 1000.0)
        deg = 2 if self.fit_type == "quadratic" else 1
        c = np.polyfit(k, y, deg)
        self.coeffs = [float(v) for v in c]
        if deg == 1:
            self.slope, self.intercept = self.coeffs
        else:
            self.slope = self.intercept = None
        pred = np.polyval(c, k)
        self.r_squared = float(1 - np.sum((y - pred) ** 2) / np.sum((y - y.mean()) ** 2))
        self.kav_min, self.kav_max = float(k.min()), float(k.max())
        self._fit_rs(g)
        return self

    def _fit_rs(self, g: pd.DataFrame) -> None:
        self.rs_coeffs = self.rs_r_squared = None
        if not self.rs_fit_type:
            return
        if self.rs_fit_type not in RS_FIT_TYPES:
            raise ValueError(f"rs_fit_type must be one of {RS_FIT_TYPES}")
        ok = g[np.isfinite(g["rs_nm"])]
        if len(ok) < 2:
            return
        x = self._rs_x(ok["Kav"].to_numpy())
        y = ok["rs_nm"].to_numpy()
        good = np.isfinite(x)
        if good.sum() < 2:
            return
        b, a = np.polyfit(x[good], y[good], 1)
        self.rs_coeffs = [float(a), float(b)]
        pred = a + b * x[good]
        ss = np.sum((y[good] - y[good].mean()) ** 2)
        self.rs_r_squared = float(1 - np.sum((y[good] - pred) ** 2) / ss) if ss > 0 else None

    def _rs_x(self, kav):
        kav = np.asarray(kav, dtype=float)
        if self.rs_fit_type == "ackers":
            from scipy.special import erfcinv
            with np.errstate(invalid="ignore", divide="ignore"):
                return erfcinv(np.clip(kav, 1e-6, 2 - 1e-6))
        return kav

    @property
    def fitted(self) -> bool:
        return self.coeffs is not None or self.slope is not None

    def _poly(self):
        if self.coeffs is not None:
            return np.asarray(self.coeffs, dtype=float)
        if self.slope is not None:
            return np.array([self.slope, self.intercept], dtype=float)
        raise ValueError("calibration not fitted yet: call fit()")

    # ---- using the calibration -------------------------------------------
    def in_range(self, Ve_ml, V0_ml: float | None = None):
        k = self.kav(Ve_ml, V0_ml)
        lo = 0.0 if self.kav_min is None else self.kav_min
        hi = 1.0 if self.kav_max is None else self.kav_max
        return (k >= lo - _EPS) & (k <= hi + _EPS)

    def mw_kDa(self, Ve_ml, V0_ml: float | None = None, limit: bool = True):
        """Estimated MW (kDa). NaN outside the range of the standards (limit=True)."""
        k = self.kav(Ve_ml, V0_ml)
        mw = 10 ** np.polyval(self._poly(), k) / 1000.0
        return np.where(self.in_range(Ve_ml, V0_ml), mw, np.nan) if limit else mw

    def rs_nm(self, Ve_ml, V0_ml: float | None = None, limit: bool = True):
        """Estimated Stokes radius (nm), or NaN where there is no Rs fit or outside the standards."""
        k = self.kav(Ve_ml, V0_ml)
        if self.rs_coeffs is None:
            return np.full(np.shape(k), np.nan)
        rs = self.rs_coeffs[0] + self.rs_coeffs[1] * self._rs_x(k)
        return np.where(self.in_range(Ve_ml, V0_ml), rs, np.nan) if limit else rs

    def table(self) -> pd.DataFrame:
        """One row per standard and run, with its Kav, fitted MW and error."""
        rows = []
        for s in self.standards:
            k = self.standard_kav(s)
            fit = float(10 ** np.polyval(self._poly(), k) / 1000.0) if self.fitted else np.nan
            rows.append({"standard": s.name, "run": s.run, "MW_kDa": s.mw_kDa, "Ve_ml": s.Ve_ml,
                         "V0_ml": self.V0_ml if s.V0_ml is None else s.V0_ml, "Kav": k,
                         "fit_MW_kDa": fit, "error_pct": (fit / s.mw_kDa - 1) * 100})
        return pd.DataFrame(rows)

    def check_run(self, metadata: dict) -> list[str]:
        """Warnings when a run's column type or flow rate differs from this calibration's."""
        out = []
        c = self.conditions or {}
        col = metadata.get("Column_type")
        if c.get("column_type") and col and str(col).strip() != str(c["column_type"]).strip():
            out.append(f"column {col} ≠ calibration {c['column_type']}")
        try:
            f_run, f_cal = float(metadata.get("Flowrate (ml/min)")), float(c.get("flow_ml_min"))
            if abs(f_run - f_cal) > 0.01 * f_cal:
                out.append(f"flow {f_run:g} ml/min ≠ calibration {f_cal:g} ml/min")
        except (TypeError, ValueError):
            pass
        return out

    # ---- files ------------------------------------------------------------
    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls, path: str) -> "ColumnCalibration":
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        known = {f.name for f in fields(Standard)}
        d["standards"] = [Standard(**{k: v for k, v in s.items() if k in known}) for s in d.get("standards", [])]
        d = {k: v for k, v in d.items() if k in {f.name for f in fields(cls)}}
        cal = cls(**d)
        if cal.coeffs is None and cal.slope is not None:      # a 0.1 file: straight line
            cal.coeffs = [cal.slope, cal.intercept]
            cal.fit_type = "linear"
        if cal.kav_min is None and cal.standards:
            k = [cal.standard_kav(s) for s in cal.standards]
            cal.kav_min, cal.kav_max = float(min(k)), float(max(k))
        return cal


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


def run_date(metadata: dict) -> str:
    """'2026_Dec_22' from FPLC_GUI's 'Year/Date/Time' ('2026_Dec_22_121334'), or ''."""
    stamp = str(metadata.get("Year/Date/Time", ""))
    parts = stamp.split("_")
    return "_".join(parts[:3]) if len(parts) >= 3 else ""
