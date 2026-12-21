# fplc_analysis

Processing and analysis of chromatography runs recorded by FPLC_GUI.

The analysis code is kept separate from the instrument software so that it can
run on the GUI Pi, a laptop or any other computer, and so that a slow or failed
analysis can never affect a run in progress. This folder currently holds the
calculation package and its tests; a standalone window (`app/`) will follow.

## What it does

- **Reads FPLC_GUI run files** (`*.csv` plus `*_run_notes.csv`). Absorbance is
  rebuilt from the raw voltage (`AU = volt × AUFS / full-scale volts`), because
  the logged `Chan1_AU280 (AU)` column is clamped at 0.001 AU and loses
  everything below zero. Blank rows written at step changes stay as gaps.
- **Finds peaks** with settings in ml, not data points: Savitzky–Golay
  smoothing window (`smooth_ml`, default 0.05 ml), optional AsLS baseline,
  minimum prominence (`min_prominence`, default 0.003 AU) and minimum spacing
  (`min_distance_ml`, default 0.1 ml). A peak must rise above the dips on either
  side by the minimum prominence, which removes the ripples that the old
  height-only rule counted as peaks.
- **Describes each peak**: elution volume (apex), height, prominence, width at
  half height, start and end, area above a straight line drawn between start and
  end, and the fraction that collected the apex.
- **Calibrates SEC columns**: V0 from a Blue Dextran run, Vt from the bed volume,
  Kav = (Ve − V0)/(Vt − V0), and a least-squares fit of log10(MW) against Kav.
  Calibrations are saved as JSON, one file per column, in `columns/`.

Width and area are approximate for peaks that overlap without returning to
baseline (β-amylase and yADH, for example): there the half-height width is
measured on the combined shape.

## Quick start

```python
from fplc_analysis import load_run, analyse, Settings, ColumnCalibration

run = load_run("2026_Dec_19_132321_Calb.csv")
result = analyse(run, Settings(min_prominence=0.003))
print(result.peaks)

cal = ColumnCalibration.load("columns/superose6_increase_10-300_2026-12.json")
print(cal.table())
print(cal.mw_kDa(result.peaks["Ve_ml"]))
```

Requirements: Python 3.9+, numpy, pandas, scipy; `pybaselines` only for the
AsLS baseline (`pip install pybaselines`).

## Tests

From this folder:

```bash
python -m pytest tests
```

The tests use two reference runs on a Superose 6 Increase 10/300 GL column
(0.5 ml/min, 20 mM HEPES pH 7.5, 100 mM NaCl), in `tests/data/`:

- `2026_Dec_19_132321_Calb` — thyroglobulin, apoferritin, β-amylase, yeast ADH,
  conalbumin, RNase A
- `2026_Dec_20_122409_BluDex` — Blue Dextran 2000 (void volume)

They check that the old GUI Peak_ID settings still reproduce the 17 peaks it
reported for the standards run, that the new settings find exactly the six
standards, that V0 is 8.60 ml, that the calibration fit and its saved file
round-trip, and that a step-change gap does not break peak detection.
