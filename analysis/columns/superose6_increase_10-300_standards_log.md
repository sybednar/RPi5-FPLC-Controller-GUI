# Superose 6 Increase 10/300 GL: calibration standards log

Column: Superose 6 Increase 10/300 GL (Cytiva). Vt (bed volume) 24 ml.
All runs: 0.5 ml/min, 20 mM HEPES pH 7.5, 100 mM NaCl, 100 µl load, UV-M II at 0.2 AUFS (280 nm), 0.5 ml fractions.

## Runs

| Run file | Date | Sample | Contents | Result (fplc_analysis 0.1.0) |
|---|---|---|---|---|
| 2026_Dec_19_132321_Calb | 19 Dec 2026 | Standards I | Thyroglobulin 3 mg/ml, apoferritin 1 mg/ml, β-amylase 3 mg/ml, yADH 3 mg/ml, conalbumin 3 mg/ml, RNase A 3 mg/ml, plus a small amount of cytochrome c as a colour marker (not recorded in the run notes) | Ve 12.963, 14.528, 15.541, 16.161, 17.143, 19.453 ml; small late peak 25.08 ml (fraction 51), probably cytochrome c retained by the matrix (to confirm by colour / A410) |
| 2026_Dec_20_122409_BluDex | 20 Dec 2026 | Blue Dextran I | Blue Dextran 2000 kDa, 2 mg/ml, 0.1 ml | V0 8.597 ml |
| 2026_Dec_22_121334_CalbII | 22 Dec 2026 | Standards II | Thyroglobulin, β-amylase, carbonic anhydrase, 3 mg/ml each | Ve 12.820, 15.497, 18.208 ml; all three peaks symmetric (tailing 1.06–1.21); small late peak 25.00 ml (fraction 52) |
| 2026_Dec_22_134629_ACETONE | 22 Dec 2026 | Acetone | 2% acetone, 0.1 ml (as the manufacturer recommends) | Apex 21.152 ml (total liquid volume); unusual shape: steep rise, tailing (2.2 at 10% height), sharp fall at ~22.45 ml; ~1,970 plates from the half-height width |
| 2026_Dec_22_151658_BluDexII | 22 Dec 2026 | Blue Dextran II | Blue Dextran 2000 kDa, 2 mg/ml | V0 8.550 ml |

## Standard stocks

| Standard | Run I (19 Dec) | Run II (22 Dec) |
|---|---|---|
| Thyroglobulin | Older stock, 25 mg/ml, buffer unknown, stored at −80 °C (prepared by a student) | **Fresh**: Sigma T9145, pre-weighed 35 mg/vial, dissolved in 20 mM HEPES pH 7.5, 100 mM NaCl, 5% glycerol |
| β-Amylase | Sigma A8781, 15 mg/vial, dissolved in the run buffer, 50 µl aliquots in 600 µl tubes, snap-frozen in liquid nitrogen, stored at −80 °C | Same stock: one frozen aliquot thawed |
| Carbonic anhydrase | — | **Fresh**: Sigma C7025, 15 mg/vial, dissolved to 15 mg/ml (15 mg in 1 ml buffer), used the same day |
| Apoferritin, yADH, conalbumin, RNase A | Stock details not recorded | — |
| Cytochrome c | Small amount as colour marker | Not recorded as included (late peak present: check) |

Run II mix: thawed β-amylase aliquot mixed with thyroglobulin and carbonic anhydrase to 3 mg/ml each in run buffer, centrifuged 5 min at 14,000 rpm, 100 µl loaded.

## Observations

- β-Amylase (same frozen stock both runs) moved −0.044 ml between runs, matching the Blue Dextran shift (−0.047 ml): its Kav is unchanged (0.451 vs 0.450). Column reproducibility day to day is about 0.05 ml.
- Thyroglobulin moved −0.143 ml (three times the general shift) and gave 2.6× the peak area at the same nominal 3 mg/ml when the fresh stock replaced the old one. The fresh stock is the better reference; the old stock may have lost protein or changed in oligomeric state.
- Running standards as separate, well-spaced mixes (Run II) gave symmetric, baseline-resolved peaks; in Run I, apoferritin and yADH overlapped thyroglobulin and β-amylase.
- Calibration fits (Kav with each day's V0, Vt 24 ml): Run I alone, straight line R² 0.976; both runs (7 standards, means where repeated), straight line R² 0.976, second-order R² 0.992.

## Calibration file

`superose6_increase_10-300_2026-12.json`, rebuilt 29 Dec 2026 in fplc_analysis 0.3.1 (replaces the 0.1 file of 21 Dec):

- Standards: Run I (six-protein mix, auto-assigned) and Run II (thyroglobulin, β-amylase, carbonic anhydrase), 9 points, 7 standards, thyroglobulin and β-amylase in both runs (means used in the fit). Min prominence 0.003, so the small apoferritin peak (14.528 ml) is found.
- V0: Run II uses BluDexII of the same day (8.550 ml); Run I had no Blue Dextran run that day and uses the mean of both (8.573 ml). Vt 24 ml.
- Fit: second order, log10 MW = −4.1730·Kav² − 0.0943·Kav + 6.2279, R² 0.989; MW range 12–747 kDa (Kav 0.28–0.71). A straight line gives R² 0.972. Rs: linear in Kav, Rs = 12.967 − 16.563·Kav (nm), R² 0.992.
- Not assigned: the small 17.126 ml peak in Run II and the ~25 ml peaks of both runs (past Vt).
- The file names its runs, so *Open its runs* opens all four.
- R² is a little below the 0.992 noted above because Run I now uses the mean V0 of both Blue Dextran runs instead of Dec 20 alone. Leaving out the older Run I thyroglobulin gives the same R² (0.989).

## To do

- Confirm the identity of the ~25 ml peak (fractions 51–52 red? A410?).
- Repeat apoferritin (fresh, 2–3 mg/ml) if this column is calibrated again.
- Record stock details (catalogue number, buffer, storage) in the run notes at the time of each run.
