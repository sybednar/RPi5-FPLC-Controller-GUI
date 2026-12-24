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
  half prominence, start and end, area above a straight line drawn between start and
  end, and the fraction that collected the apex.
- **Calibrates SEC columns**: V0 from a Blue Dextran run, Vt from the bed volume,
  Kav = (Ve − V0)/(Vt − V0), and a least-squares fit of log10(MW) against Kav.
  Calibrations are saved as JSON, one file per column, in `columns/`.

Width and area are approximate for peaks that overlap without returning to
baseline (β-amylase and yADH, for example): there the width is measured on the
combined shape.

## Protein standards table

`standards/protein_standards.csv` is the lab's table of calibration standards:
molecular weight, subunit MW, Stokes radius (Rs, nm), sedimentation coefficient
(s20,w), partial specific volume (ml/g), whether it is one of the usual
standards, and the source of Rs and S. The Calibration tab's list of standards
and its MW values come from this file, and it holds what the Stokes-radius and
Siegel–Monty calculations need. To change a value, edit the CSV (any
spreadsheet program will do) and keep the source column up to date.

`standards/protein_standards_2026-12-23.xlsx` is the original compilation
(literature and the CRC Handbook of Biochemistry and Molecular Biology), kept
as the record the CSV was made from. Apoferritin uses Rs 6.65 nm and
s20,w 17.0 S measured by sedimentation velocity
([May et al. 2010](https://doi.org/10.1016/j.bbagen.2010.03.012)); older
gel-filtration tables give 6.1 nm. RNase A uses s20,w 2.0 S from Erickson 2009.

For the usual standards, the native mass calculated from Rs, S and partial
specific volume (Siegel–Monty, below) agrees with the listed MW within 5 %,
except RNase A (−9 %, sensitive to its low partial specific volume).

## Methods and references

What the program does to the data, step by step, with the published method
behind each step. Please cite the methods (and the software) if results from
this program appear in a publication.

1. **Absorbance from the detector signal.** A280 = detector voltage × AUFS /
   full-scale voltage (0.1 V for the UV-M II), the same conversion FPLC_GUI
   uses but without its clamp at 0.001 AU, so values below zero are kept.
2. **Smoothing (optional, on by default).** Savitzky–Golay smoothing: a local
   least-squares polynomial fit in a moving window
   ([Savitzky & Golay 1964](https://doi.org/10.1021/ac60214a047)), using
   `scipy.signal.savgol_filter` (SciPy:
   [Virtanen et al. 2020](https://doi.org/10.1038/s41592-019-0686-2)). The
   window is set in ml and converted to the nearest odd number of data points
   (default 0.05 ml, polynomial order 3).
3. **Baseline correction (optional, off by default).** Asymmetric least squares
   (AsLS) smoothing (Eilers, P.H.C. & Boelens, H.F.M. 2005, *Baseline correction
   with asymmetric least squares smoothing*, Leiden University Medical Centre
   report; no DOI), a penalised least-squares (Whittaker) smoother
   ([Eilers 2003](https://doi.org/10.1021/ac034173t)) that weights points above
   the fit less than points below it, so it follows the bottom of the trace.
   Implemented with pybaselines (Erb, D., *pybaselines: A Python library of
   algorithms for the baseline correction of experimental data*,
   [doi:10.5281/zenodo.5608581](https://doi.org/10.5281/zenodo.5608581)).
4. **Peak detection.** Local maxima of the processed trace, kept only if their
   topographic prominence (height above the higher of the two lowest points
   separating the peak from higher neighbouring signal) reaches the set minimum
   and they are at least the set distance apart: `scipy.signal.find_peaks` and
   `peak_prominences` (SciPy, above).
5. **Peak width, start, end and area.** Width is the full width at half
   prominence (`scipy.signal.peak_widths`, rel_height = 0.5). Start and end are
   the lowest points between a peak and its neighbours (valley to valley), or
   within four widths on an outer side. Area is the trapezoidal integral of the
   trace above a straight line drawn from start to end (drop-line baseline).
   These are common practice rather than a single published method.
6. **Size-exclusion calibration.** Partition coefficient
   Kav = (Ve − V0)/(Vt − V0)
   ([Laurent & Killander 1964](https://doi.org/10.1016/s0021-9673%2800%2986637-6)),
   with log10(MW) fitted to Kav by least squares, after the linear relation
   between log MW and elution volume for globular proteins shown by
   [Andrews 1964](https://doi.org/10.1042/bj0910222). MW values are apparent:
   SEC separates by size and shape in solution, not by mass.
7. **Native mass from Stokes radius and S (Siegel–Monty).**
   M = 6πηN·Rs·s20,w / (1 − v̄ρ), water at 20 °C
   ([Siegel & Monty 1966](https://doi.org/10.1016/0926-6585%2866%2990333-5);
   [Erickson 2009](https://doi.org/10.1007/s12575-009-9008-x), eq. 7.1a), with
   frictional ratio Rs/Rmin, Rmin = 0.066 M^(1/3) nm (Erickson 2009).
   `fplc_analysis.siegel_monty_mass` and `frictional_ratio`.

**Software:** NumPy ([Harris et al. 2020](https://doi.org/10.1038/s41586-020-2649-2)),
pandas ([McKinney 2010](https://doi.org/10.25080/Majora-92bf1922-00a)), SciPy and
pybaselines (above); the window uses PySide6 (Qt for Python,
https://doc.qt.io/qtforpython-6/) and pyqtgraph (https://www.pyqtgraph.org).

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
