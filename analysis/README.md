# fplc_analysis

Processing and analysis of chromatography runs recorded by FPLC_GUI.

The analysis code is kept separate from the instrument software so that it can
run on the GUI Pi, a laptop or any other computer, and so that a slow or failed
analysis can never affect a run in progress. This folder holds the calculation
package (`fplc_analysis/`), the analysis window (`app/`) and their tests.

## The analysis window

Sized for the GUI Pi's 15-inch touchscreen (1024 × 768); on a larger screen it
can be resized or maximised.

- **Runs tab**: add any number of runs and overlay them. Tick *Show* to hide or
  show a run, pick the *Active* run (the one whose peaks are found and saved),
  tick *Scale* to divide a run by its own maximum (compare shapes), tap the
  colour to change it.
- **Peaks tab**: smoothing window (ml), minimum prominence (AU), minimum spacing
  (ml) and an optional AsLS baseline; the plot and peak table update about
  0.3 s after a change. Tap a row to mark that peak on the plot.
- **Calibration tab**: choose the Blue Dextran run (V0 is taken from its main
  peak and can be edited), enter Vt, choose the standards run, then
  *Auto-assign* the six Dec 2026 standards or pick each peak's standard from
  the list (or type a name and MW). The fit, R² and the error of each standard
  update as you go. *Save…* writes the calibration as JSON (default folder
  `columns/`); the last calibration used is loaded again at start-up.
- **x-axis**: elution volume or Kav (needs a calibration). *MW labels* writes
  each peak's estimated MW on the plot. V0 and Vt are drawn as dashed lines.
- **Save results…**: writes `<run>_processed.csv` (run details, run notes, all
  settings, the calibration, the peak table and the processed trace) and
  `<run>_processed.png` (the plot as shown) to `Processed_data_and_plots/`
  beside the run, or a folder you choose.

### Starting it

On the GUI Pi (using FPLC_GUI's Python environment), from a clone of the repo in
your home folder:

```bash
cd ~/RPi5-FPLC-Controller-GUI/analysis
/home/sybednar/FPLC_GUI/bin/python -m app
```

For a menu or desktop icon, copy `install/fplc_analysis.desktop` to
`~/.local/share/applications/` (menu) or `~/Desktop/`, after checking the paths
in it.

On a Mac or PC (Python 3.9 or newer):

```bash
python3 -m pip install numpy pandas scipy PySide6 pyqtgraph pybaselines
cd RPi5-FPLC-Controller-GUI/analysis
python3 -m app                 # or: python3 -m app path/to/run.csv ...
```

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
AsLS baseline; PySide6 and pyqtgraph for the window.

AsLS `lambda` is per data point. FPLC_GUI logs about 1000 points per ml, so the
default here is 1e11 (the old Peak_ID default of 1e5 bends the baseline into
the peaks at that density).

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

`test_reference_runs.py` checks that the old GUI Peak_ID settings still reproduce the 17 peaks it
reported for the standards run, that the new settings find exactly the six
standards, that V0 is 8.60 ml, that the calibration fit and its saved file
round-trip, and that a step-change gap does not break peak detection.
`test_app.py` opens the window without a screen (Qt offscreen; skipped if
PySide6 or pyqtgraph is missing), builds the same calibration through the
Calibration tab, reloads it, reprocesses with new settings and saves results.
