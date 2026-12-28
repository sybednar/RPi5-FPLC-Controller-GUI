# Superdex 200 Increase 10/300 GL: calibration standards log

Column: Superdex 200 Increase 10/300 GL (Cytiva), never repacked as far as known.
Vt (bed volume) 24 ml (Cytiva). Cytiva separation range 10–600 kDa.
All runs: 0.5 ml/min, 20 mM HEPES pH 7.5, 100 mM NaCl, UV-M II at 0.2 AUFS (280 nm),
0.5 ml fractions. Load volume not recorded in the run notes.

## Runs

| Run file | Date | Sample | Contents | Result (fplc_analysis 0.2.0, min. prominence 0.01 AU) |
|---|---|---|---|---|
| 2026_Dec_26_125441_200CalbI | 26 Dec 2026 | Standards I | Thyroglobulin, β-amylase, carbonic anhydrase, 3 mg/ml each | Ve 8.826, 11.189, 16.165 ml. Brief dip at 11.42 ml on the β-amylase tail (0.05 AU in ~0.01 ml, not at a tube change; probably a bubble or particle in the flow cell), listed as a separate small peak at 11.463 ml and not used |
| 2026_Dec_26_144125_200Calb2 | 26 Dec 2026 | Standards II | Apoferritin, yADH, carbonic anhydrase, 3 mg/ml each | Ve 9.876, 12.159, 16.128 ml; small peak at 8.713 ml (Kav 0.027, probably aggregate), not used |
| 2026_Dec_26_163254_200BluDex | 26 Dec 2026 | Blue Dextran | Blue Dextran 2000 kDa, 2 mg/ml | V0 8.282 ml (peak top); long tail (asymmetry 3.7 at 10% height), as usual for polydisperse Blue Dextran |
| 2026_Dec_27_130735_200Ace | 27 Dec 2026 | Acetone | 2% acetone | Apex 20.809 ml (total liquid volume, 0.867 × bed volume); half-height width 0.458 ml; 38,200 plates/m (30 cm bed); asymmetry 1.43 at 10% height |

## Column volumes

| | Volume (ml) | Fraction of bed volume |
|---|---|---|
| V0 (Blue Dextran) | 8.28 | 0.345 |
| Total liquid volume (acetone) | 20.81 | 0.867 |
| Bed volume Vt (Cytiva) | 24 | 1 |

Acetone comes out before 24 ml because it measures only the liquid in the column
(between and inside the beads); the remaining ~13 % of the bed is the solid matrix.
The Superose 6 Increase column gave 0.88 (21.15 ml), so both packings look normal.
Kav uses Vt = 24 ml; using the acetone volume instead rescales Kav but gives the same fit
and the same MW for every standard.

Column efficiency: Cytiva specifies > 48,000 plates/m for this column, measured on their
test system; efficiency depends on the system (tubing, dead volumes), so 38,200 plates/m
and asymmetry 1.43 on this FPLC are the baseline for later checks. Repeat the acetone run
under the same conditions every few months; a clear fall in plates or rise in asymmetry
means the column needs cleaning.

## Calibration

Saved file: `superdex200_increase_10-300_2026-12.json` (saved on the GUI Pi as
`Superdex_200_Increase_10_300_GL_2026-12-27.json`).
V0 8.282 ml (same-day Blue Dextran) for both standards runs; Vt 24 ml.

| Standard | MW (kDa) | Ve (ml) | Kav | Error, straight line |
|---|---|---|---|---|
| Thyroglobulin | 669 | 8.826 | 0.035 | −1 % |
| Apoferritin | 481 | 9.876 | 0.101 | −13 % |
| β-Amylase | 200 | 11.189 | 0.185 | +18 % |
| yADH | 150 | 12.159 | 0.247 | +4 % |
| Carbonic anhydrase (2 runs, mean) | 29 | 16.165 / 16.128 | 0.502 / 0.499 | −6 / −4 % |

- Straight line (saved): log10 MW (Da) = 5.9218 − 2.9606 × Kav, R² 0.991; MW range of the
  standards 28–660 kDa (Kav 0.03–0.50). MW is not given outside this range.
- 2nd order: R² 0.994. The errors of the straight line alternate in sign rather than
  bending one way, so the extra term follows the scatter of individual standards
  (β-amylase high, apoferritin low) and is not kept.
- Thyroglobulin elutes just after V0 (Kav 0.035), at the top of the column's range; it is
  kept because it is resolved from the void and sets the top of the calibration.

## Observations

- Carbonic anhydrase in two runs 1.5 h apart: 16.165 and 16.128 ml (difference 0.037 ml).
- β-Amylase elutes earlier than its 200 kDa predicts (+18 %) and apoferritin later (−13 %);
  these are the largest errors of the fit.

## To do

- Record stock details (catalogue number, lot, buffer, storage) and load volume in the
  run notes of each run.
- Repeat the acetone efficiency test every few months, same conditions, and add it here.
- Degas buffer if more bubble blips appear.
