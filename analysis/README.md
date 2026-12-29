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
  colour to change it. *Calibration role* marks a run as **Void** (Blue
  Dextran; set automatically when the sample name contains "BluDex", "blue" or
  "dextran") or **Standards**.
- **Peaks tab**: smoothing window (ml), minimum prominence (AU), minimum spacing
  (ml) and an optional AsLS baseline; **Volume from** (what 0 ml is for this run) and
  **Peaks in** (which method steps are searched); the plot and peak table update about
  0.3 s after a change. Tap a row to mark that peak on the plot. With a
  calibration the table shows Kav, MW and Stokes radius (Rs); both are left
  blank ("—") outside the range of the standards rather than extrapolated. Tap
  the **S** cell twice and type the peak's sedimentation coefficient (s20,w,
  from a gradient) to get its native mass (Siegel–Monty) and frictional ratio
  f/fmin. **µg** appears once E is set in the Fractions tab. *Note* flags a flat
  top (signal clipped at a limit) and peaks outside the calibration. Scroll
  sideways for the rest of the columns.
- **Fractions tab**: one row per tube of the active run: start and end volume
  (already shifted back by the 0.212 ml delay from the UV cell to the
  collector), mean A280, and mg/ml and µg once **E** (A280 of 1 mg/ml, 1 cm;
  "Abs 0.1 %") is entered for that run. mg/ml = A280 / (response factor × E ×
  path). Delay, path (0.5 cm) and the UV-M II response factor (0.76, from five
  BSA runs) are remembered; enter the amount *Loaded* to see the recovery.
  Tubes that hold a peak top are shown in cyan.
- **Calibration tab**: lists every peak of every **Standards** run. Each
  standards run uses V0 from the **Void** run of the same day, or the mean of
  all void runs if there is none that day; V0 is typed in only when no void run
  is open. Enter Vt (bed volume), then *Auto-assign* (the six-protein mix only)
  or pick each peak's standard from the list (or type a name, and tap the MW
  cell to type its MW). A standard measured in several runs is averaged.
  Choose *Straight line* or *2nd order* for log10 MW against Kav, and an Rs fit
  (*linear* in Kav, or *Ackers*: Rs against erfc⁻¹(Kav)). The fit, R², the
  error of each standard and the MW range covered update as you go. *Save…*
  writes the calibration as JSON (default folder `columns/`), with the
  conditions of the standards runs (column, flow, AUFS, buffer); the last
  calibration used is loaded again at start-up, and 0.1 files still load.
  *Open its runs* opens the runs a loaded calibration was made from, to show their
  chromatograms (a calibration file holds the numbers, not the traces).
- **Warnings** replace the calibration name at the top right (in orange; tap or
  hover for all of them) when the active run was made on another column type
  or at another flow rate than the calibration, or has a clipped peak.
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

For desktop and menu icons (FPLC GUI and FPLC Analysis), run
`bash ~/RPi5-FPLC-Controller-GUI/icons/install_icons.sh` (see `../icons/README.md`;
check the paths in `install/fplc_analysis.desktop` first on another system).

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
- **Calibrates SEC columns**: V0 from Blue Dextran runs (each standards run
  with its own day's V0), Vt from the bed volume, Kav = (Ve − V0)/(Vt − V0),
  and a least-squares fit of log10(MW) against Kav (straight line or 2nd
  order) through the mean Kav of each standard. MW is given only inside the
  Kav range of the standards. Optional Stokes-radius fit, linear in Kav or
  after Ackers (Rs against erfc⁻¹(Kav)). Calibrations are saved as JSON, one
  file per column, in `columns/`.
- **Works out amounts**: per tube and per peak, from A280, the flow cell's
  path length and response factor and the protein's E; the trace level before
  the first peak is subtracted first (not needed with AsLS on).
- **Native mass from Rs and S** (Siegel & Monty 1966): M = 6πηN·Rs·S / (1 − v̄ρ),
  with water at 20 °C and v̄ 0.73 ml/g, and f/fmin = Rs / Rmin with
  Rmin = 0.066·M^(1/3) nm.
- **Flags flat tops**: the same raw maximum repeated ten or more times, as when
  the monitor output or the converter saturates.
- **Drops doubled fraction marks**: a mark closer than 20 % of the usual
  spacing to the one before is ignored.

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
8. **Stokes radius from elution.** Rs of the standards fitted against Kav
   (linear), or against erfc⁻¹(Kav) as proposed by
   [Ackers 1967](https://doi.org/10.1016/s0021-9258%2818%2995955-7); Rs is not
   given outside the Kav range of the standards.
9. **Protein amounts.** Beer–Lambert law: concentration (mg/ml) =
   A280 / (E × path), where E is the absorbance of 1 mg/ml in 1 cm, with the
   detector's reading divided by its response factor (UV-M II against a
   spectrophotometer: 0.76, measured with BSA). Mass is the area under the
   trace (AU·ml) divided by the same factor. Tube boundaries are the fraction
   marks moved back by the delay volume between the flow cell and the collector.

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
- `2026_Dec_22_121334_CalbII` — thyroglobulin, β-amylase, carbonic anhydrase
- `2026_Dec_22_151658_BluDexII` — Blue Dextran 2000, same day
- `2026_Dec_22_134629_ACETONE` — 2 % acetone (total liquid volume)

`test_reference_runs.py` checks that the old GUI Peak_ID settings still reproduce the 17 peaks it
reported for the standards run, that the new settings find exactly the six
standards, that V0 is 8.60 ml, that the calibration fit and its saved file
round-trip, and that a step-change gap does not break peak detection.
`test_app.py` opens the window without a screen (Qt offscreen; skipped if
PySide6 or pyqtgraph is missing), builds the same calibration through the
Calibration tab, reloads it, reprocesses with new settings and saves results.
It also combines the Dec 19 and Dec 22 standards (each with its own day's V0),
switches to the 2nd-order and Rs fits, types in an S value, fills the fraction
table with E set, checks the flow-rate warning and the AsLS baseline display,
and loads a 0.1 calibration file.

## Version notes

- **0.3.2** (Dec 2026): step labels stay tidy: a label whose line is out of view is
  hidden, labels move down out of the legend's way, and a label near the right edge
  goes to the left of its line.
- **0.3.1** (Dec 2026): **Open its runs** (Calibration tab) opens the Blue Dextran and
  standards runs a calibration was made from, looked up in the run folder
  (`~/FPLC_Run_Data` or the last folder used), with their roles left at "—" so the
  loaded calibration stays in use. The tab lists those runs by name after **Load…**.
  The window title shows the package version.
- **0.3.0** (Dec 2026): method steps. Each run's steps are read from the Step columns
  that FPLC_GUI 0.7.3 and later writes (older runs: from the method in the run notes),
  drawn as dashed lines with labels, and the whole method is shown on the x-axis. In
  the Peaks tab, **Volume from** chooses what 0 ml is (the injection, the start of the
  run, the start of any step such as a gradient, or *Manual* when injection and
  elution were saved as separate runs) and **Peaks in** chooses which steps are
  searched for peaks (by default from the injection on, so an equilibration step
  recorded before it is shown but not searched). Ion exchange and nickel columns
  (Mono Q, Mono S, His Trap) default to the start of the gradient step. Saved results
  list the steps, the zero point and the steps searched.
- **0.2.1** (Dec 2026): methods that pump before injecting (for example a LOAD step
  before the INJECT step) are read correctly. FPLC_GUI counts volume from the start of
  the run; the program now finds the volume pumped before the first INJECT step in the
  run notes and counts every volume from the injection, as in the calibration runs. The
  Runs tab and the saved results say where the injection was.
- **0.2.0** (Dec 2026): calibration from several standards runs, run roles,
  2nd-order fit, MW limited to the standards' range, Stokes-radius fit,
  Siegel–Monty mass and f/fmin from typed-in S values, Fractions tab with mg/ml
  and µg per tube and per peak, delay-corrected tube volumes, flat-top flag,
  doubled fraction marks dropped, AsLS baseline drawn, calibration conditions
  stored and checked against each run.
- **0.1.0** (Dec 2026): first window: overlays, peak table, single-run
  calibration, export.
