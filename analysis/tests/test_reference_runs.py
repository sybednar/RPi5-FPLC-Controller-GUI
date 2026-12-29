"""Checks against the Dec 2026 Superose 6 Increase 10/300 GL reference runs.

Run from the analysis/ folder:   python -m pytest tests
"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from fplc_analysis import (ColumnCalibration, Settings, analyse, load_run,  # noqa: E402
                           match_standards, void_volume)

DATA = os.path.join(HERE, "data")
STANDARDS = os.path.join(DATA, "2026_Dec_19_132321_Calb.csv")
BLUE_DEXTRAN = os.path.join(DATA, "2026_Dec_20_122409_BluDex.csv")
NAMES = ["Thyroglobulin", "Apoferritin", "beta-Amylase", "yADH", "Conalbumin", "RNase A"]
MW_KDA = [669, 443, 200, 150, 75, 13.7]


def test_metadata_and_signal():
    run = load_run(STANDARDS)
    assert run.metadata["Column_type"] == "Superose-6"
    assert run.au_source == "voltage"
    assert abs(run.points_per_ml - 1016.8) < 1
    # rebuilt AU agrees with the logged column wherever that is not clamped
    logged = run.data["Chan1_AU280 (AU)"].to_numpy()
    ok = logged > 0.002
    assert np.allclose(run.au[ok], logged[ok], atol=1e-4)
    # and keeps the values below zero that the logged column loses
    assert (run.au < 0).sum() > 20000


def test_old_gui_algorithm_reproduced():
    """GUI defaults (SG 51 points, 5 % height, 100 points apart, no prominence
    limit) on the logged column give the 17 peaks seen in step 1."""
    run = load_run(STANDARDS, use_voltage=False)
    ppm = run.points_per_ml
    s = Settings(smooth_ml=51 / ppm, min_prominence=0.0, min_distance_ml=100 / ppm,
                 min_height=0.05 * 0.2859)
    res = analyse(run, s)
    assert len(res.peaks) == 17
    assert res.peaks["Ve_ml"].iloc[0] == pytest.approx(12.963, abs=0.002)
    assert res.peaks["Ve_ml"].iloc[-1] == pytest.approx(19.449, abs=0.002)


def test_prominence_finds_the_six_standards():
    res = analyse(load_run(STANDARDS))
    protein = res.peaks[res.peaks["Ve_ml"] < 24.0]
    assert len(protein) == 6
    expected = [12.963, 14.53, 15.541, 16.161, 17.143, 19.45]
    assert protein["Ve_ml"].to_numpy() == pytest.approx(expected, abs=0.04)
    # apex 12.963 ml reaches the collector 0.212 ml later (13.175 ml): fraction 27 (13.0-13.5 ml)
    assert protein["fraction"].iloc[0] == 27


def test_void_volume_from_blue_dextran():
    res = analyse(load_run(BLUE_DEXTRAN))
    assert void_volume(res.peaks) == pytest.approx(8.597, abs=0.005)


def test_calibration_fit(tmp_path):
    V0 = void_volume(analyse(load_run(BLUE_DEXTRAN)).peaks)
    std = analyse(load_run(STANDARDS)).peaks
    cal = ColumnCalibration("Superose 6 Increase 10/300 GL", V0_ml=V0, Vt_ml=24.0,
                            standards=match_standards(std, NAMES, MW_KDA, Vt_ml=24.0)).fit()
    assert cal.slope == pytest.approx(-4.14, abs=0.05)
    assert cal.r_squared == pytest.approx(0.975, abs=0.005)
    assert np.isnan(cal.mw_kDa(5.0))           # before V0: no estimate
    path = tmp_path / "cal.json"
    cal.save(path)
    again = ColumnCalibration.load(path)
    assert again.mw_kDa(15.0) == pytest.approx(cal.mw_kDa(15.0))


def test_step_gap_does_not_break_detection():
    """A NaN row (as FPLC_GUI writes at a step change) inside a run."""
    run = load_run(STANDARDS)
    gap = int(np.searchsorted(run.volume, 11.0))
    run.au = run.au.copy(); run.volume = run.volume.copy()
    run.au[gap] = np.nan; run.volume[gap] = np.nan
    res = analyse(run)
    assert np.isnan(res.smoothed[gap])
    assert len(res.peaks[res.peaks["Ve_ml"] < 24.0]) == 6


def test_wrong_peak_count_is_refused():
    std = analyse(load_run(STANDARDS)).peaks
    with pytest.raises(ValueError):
        match_standards(std, NAMES[:5], MW_KDA[:5], Vt_ml=24.0)


def test_standards_table():
    from fplc_analysis import frictional_ratio, load_standards, siegel_monty_mass
    table = {s.name: s for s in load_standards()}
    usual = {n for n, s in table.items() if s.usual}
    assert usual == {"RNase A", "Carbonic anhydrase", "Ovalbumin", "Conalbumin", "yADH",
                     "beta-Amylase", "Apoferritin", "Thyroglobulin"}
    for n in usual - {"RNase A"}:         # Siegel-Monty mass within 6 % of the listed MW
        s = table[n]
        assert siegel_monty_mass(s.rs_nm, s.s20w, s.vbar_ml_g) == pytest.approx(s.mw_da, rel=0.06), n
    assert table["Apoferritin"].rs_nm == 6.65 and table["Apoferritin"].s20w == 17.0
    assert 1.0 < frictional_ratio(table["Thyroglobulin"].rs_nm, table["Thyroglobulin"].mw_da) < 1.6


# ---- 0.2.1: methods that pump before injecting ---------------------------------
def test_injection_offset_from_method():
    """Dec 28 run: step 1 pumps 2.5 ml on LOAD, step 2 injects. Volumes must be counted
    from the injection, as in the calibration runs (which inject at step 1)."""
    from fplc_analysis import load_run, analyse, Settings, FractionSettings, baseline_offset, fraction_table
    r = load_run(os.path.join(DATA, "2026_Dec_28_122948_UNKNWN.csv"))
    assert r.injection_ml == 2.5
    assert abs(float(np.nanmin(r.volume))) < 0.01            # recording starts at injection
    res = analyse(r, Settings(min_prominence=0.01))
    ve = res.peaks["Ve_ml"].round(2).tolist()
    assert ve == [8.79, 11.14, 16.13]                         # CalbI (Dec 26): 8.83, 11.19, 16.17
    assert res.peaks["fraction"].tolist() == [19, 23, 33]
    # carbonic anhydrase II, E 1.732: about 300 ug loaded
    fs = FractionSettings(abs_01pct=1.732)
    ug = res.peaks["area_AU_ml"].iloc[2] / (fs.response_factor * 1.732 * fs.path_cm) * 1000
    assert 300 < ug < 360


def test_calibration_runs_have_no_offset():
    from fplc_analysis import load_run
    for name in ("2026_Dec_19_132321_Calb.csv", "2026_Dec_22_121334_CalbII.csv"):
        assert load_run(os.path.join(DATA, name)).injection_ml == 0.0


# ---- 0.3: method steps and the zero point -------------------------------------
import shutil


def test_steps_from_step_columns():
    """FPLC_GUI 0.7.3+ run: equilibration (LOAD, UV on), Blue Dextran INJECT step,
    wash (LOAD, UV off). Steps come from the Step columns, UV-off steps from the notes."""
    from fplc_analysis import load_run, analyse, Settings, limit_to_steps
    r = load_run(os.path.join(DATA, "2026_Dec_28_174558_multistep.csv"))
    assert [(s["step"], s["valve"], s["start"], s["end"], s["recorded"]) for s in r.steps] == [
        (1, "LOAD", 0.0, 2.5, True), (2, "INJECT", 2.5, 17.5, True), (3, "LOAD", 17.5, 27.5, False)]
    assert r.injection_ml == 2.5 and r.zero_mode == "injection"
    assert abs(float(np.nanmin(r.volume)) + 2.5) < 0.01          # equilibration at negative volume
    res = limit_to_steps(analyse(r, Settings(min_prominence=0.01)), (2,))
    assert res.peaks["Ve_ml"].round(2).tolist() == [8.23]          # V0 (Dec 26: 8.28)
    r.set_zero("run")
    assert round(float(analyse(r, Settings(min_prominence=0.01)).peaks["Ve_ml"].iloc[0]), 2) == 10.73
    r.set_zero("manual", manual_ml=5.0)                            # run began 5 ml after injection
    assert round(float(analyse(r, Settings(min_prominence=0.01)).peaks["Ve_ml"].iloc[0]), 2) == 15.73


def test_gradient_steps_and_ion_exchange_default(tmp_path):
    from fplc_analysis import load_run
    r = load_run(os.path.join(DATA, "2026_Dec_29_112142_3stepGrad.csv"))
    g = r.steps[1]
    assert (g["valve"], g["mode"], g["b_min"], g["b_max"], g["start"], g["end"]) == ("INJECT", "Gradient", 0.0, 100.0, 2.0, 4.5)
    assert r.zero_mode == "injection" and r.injection_ml == 2.0      # Superdex: from the injection
    b = r.pumpB_percent[r.step_of_row == 2]
    assert b[0] < 1 and 99 < b[-1] <= 100                           # controller 0.6.6: 0 -> 100 %
    # the same run as if on a Mono Q column: 0 ml = start of the gradient step
    for suffix in (".csv", "_run_notes.csv"):
        shutil.copy(os.path.join(DATA, "2026_Dec_29_113649_1stepgrad" + suffix), tmp_path / ("monoq" + suffix))
    p = tmp_path / "monoq.csv"
    p.write_text(p.read_text().replace("Superdex-200", "Mono Q 5/50"))
    m = load_run(str(p))
    assert (m.zero_mode, m.zero_step) == ("step", 1) and m.zero_label().startswith("start of step 1")


def test_old_runs_get_steps_from_notes():
    from fplc_analysis import load_run
    r = load_run(os.path.join(DATA, "2026_Dec_28_122948_UNKNWN.csv"))   # FPLC_GUI 0.7.2: no Step column
    assert [s["recorded"] for s in r.steps] == [False, True, False]
    assert np.all(r.step_of_row[np.isfinite(r.volume)] == 2)
    c = load_run(os.path.join(DATA, "2026_Dec_19_132321_Calb.csv"))
    assert len(c.steps) == 1 and c.zero_label() == "start of the run (= injection)"
