"""The lab's table of protein standards: molecular weight, Stokes radius (Rs),
sedimentation coefficient (s20,w) and partial specific volume, with sources.

The table lives in standards/protein_standards.csv beside this package, so a
value is changed by editing that one file. The original spreadsheet it was
made from is archived next to it.
"""
from __future__ import annotations

import csv
import math
import os
from dataclasses import dataclass

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "standards", "protein_standards.csv")

# Water at 20 C, for the Siegel-Monty mass (Erickson 2009, eq. 7.1a)
_ETA_POISE = 0.01002
_RHO = 0.9982
_AVOGADRO = 6.02214e23


def _float(text: str) -> float:
    try:
        return float(text)
    except (TypeError, ValueError):
        return math.nan


@dataclass
class ProteinStandard:
    name: str
    full_name: str
    mw_da: float
    subunit_mw_da: str
    rs_nm: float
    s20w: float
    vbar_ml_g: float
    usual: bool
    rs_source: str
    s_source: str
    notes: str

    @property
    def mw_kDa(self) -> float:
        return self.mw_da / 1000.0


def load_standards(path: str = DEFAULT_PATH) -> list[ProteinStandard]:
    """Read the standards table. Empty cells become NaN."""
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not row.get("name"):
                continue
            out.append(ProteinStandard(
                name=row["name"].strip(), full_name=row.get("full_name", "").strip(),
                mw_da=_float(row.get("mw_da")), subunit_mw_da=row.get("subunit_mw_da", "").strip(),
                rs_nm=_float(row.get("rs_nm")), s20w=_float(row.get("s20w")),
                vbar_ml_g=_float(row.get("vbar_ml_g")),
                usual=row.get("usual", "").strip().lower() in ("yes", "y", "true", "1"),
                rs_source=row.get("rs_source", "").strip(), s_source=row.get("s_source", "").strip(),
                notes=row.get("notes", "").strip()))
    return out


def siegel_monty_mass(rs_nm: float, s20w: float, vbar_ml_g: float = 0.73) -> float:
    """Native mass (Da) from Stokes radius and sedimentation coefficient
    (Siegel & Monty 1966; Erickson 2009 eq. 7.1a), water at 20 C."""
    return (6 * math.pi * _ETA_POISE * _AVOGADRO * rs_nm * 1e-7 * s20w * 1e-13
            / (1 - vbar_ml_g * _RHO))


def frictional_ratio(rs_nm: float, mass_da: float) -> float:
    """Rs / Rmin, with Rmin = 0.066 M^(1/3) nm (Erickson 2009 eq. 2.2)."""
    return rs_nm / (0.066 * mass_da ** (1.0 / 3.0))
