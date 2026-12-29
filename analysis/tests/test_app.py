"""Window tests, run without a screen (Qt 'offscreen').

    python -m pytest tests          (from the analysis/ folder)

Skipped where PySide6 or pyqtgraph is not installed.
"""
import csv
import os
import sys

import numpy as np
import pyqtgraph as pg
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtCore import QCoreApplication, QEvent, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402

DATA = os.path.join(HERE, "data")
STANDARDS = os.path.join(DATA, "2026_Dec_19_132321_Calb.csv")
BLUE_DEXTRAN = os.path.join(DATA, "2026_Dec_20_122409_BluDex.csv")


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    theme.apply(a)
    return a


@pytest.fixture
def window(app, tmp_path):
    store = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    w = MainWindow(store)
    w.resize(1024, 740)
    w.show()
    w.open_runs([STANDARDS, BLUE_DEXTRAN])
    app.processEvents()
    yield w
    w.close()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def set_role(w, name, role):
    from app.runs_tab import ROLE_LABELS
    row = [e.label for e in w.ws.runs].index(name)
    combo = w.runs_tab.table.cellWidget(row, 3)
    combo.setCurrentIndex([k for k, _ in ROLE_LABELS].index(role))


def build_calibration(w, app):
    set_role(w, "2026_Dec_20_122409_BluDex", "void")       # already guessed from the name
    set_role(w, "2026_Dec_19_132321_Calb", "standards")
    app.processEvents()
    c = w.cal_tab
    c.auto_assign()
    app.processEvents()
    return c


def test_runs_open_and_peaks_listed(window):
    assert len(window.ws.runs) == 2
    assert window.ws.active == 0
    assert window.peaks_tab.table.rowCount() == 7          # six standards + the small peak past Vt
    assert window.peaks_tab.table.item(0, 1).text() == "12.963"


def test_calibration_built_in_window(window, app):
    c = build_calibration(window, app)
    cal = window.ws.calibration
    assert c.v0.value() == pytest.approx(8.597, abs=0.001)
    assert len(cal.standards) == 6
    # the window's fit equals the package's, with MW taken from the standards table
    from fplc_analysis import ColumnCalibration, Standard, load_standards
    mw = {s.name: s.mw_kDa for s in load_standards()}
    ref = ColumnCalibration("ref", cal.V0_ml, 24.0,
                            [Standard(s.name, mw[s.name], s.Ve_ml, V0_ml=s.V0_ml) for s in cal.standards]).fit()
    assert cal.slope == pytest.approx(ref.slope) and cal.r_squared == pytest.approx(ref.r_squared)
    assert cal.r_squared > 0.96
    # MW now shown in the peak table
    assert float(window.peaks_tab.table.item(0, 3).text()) == pytest.approx(float(ref.mw_kDa(12.963)), abs=0.1)
    # Kav axis becomes available and draws
    window.axis.setCurrentIndex(1)
    app.processEvents()
    assert window.plot.getAxis("bottom").labelText == "Kav"


def test_calibration_save_and_load(window, app, tmp_path):
    c = build_calibration(window, app)
    path = str(tmp_path / "cal.json")
    c.save_to(path)
    slope = window.ws.calibration.slope
    store = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    w2 = MainWindow(store)                                  # reloads the last calibration by itself
    assert w2.ws.calibration is not None
    assert w2.ws.calibration.slope == pytest.approx(slope)
    w2.close()


def test_settings_change_reprocesses(window):
    window.peaks_tab.prom.setValue(0.05)
    window.reprocess()
    assert window.peaks_tab.table.rowCount() == 4           # only peaks with prominence >= 0.05 AU
    window.peaks_tab.prom.setValue(0.003)
    window.reprocess()
    assert window.peaks_tab.table.rowCount() == 7


def test_display_options(window, app):
    window.ws.runs[1].visible = False
    window.ws.runs[0].scale_to_max = True
    window.after_display_changed()
    window.select_peak(2)
    app.processEvents()
    window.remove_run(1)
    assert len(window.ws.runs) == 1 and window.ws.active == 0


def test_save_results(window, app, tmp_path):
    build_calibration(window, app)
    paths = window.save_results(str(tmp_path))
    assert all(os.path.exists(p) for p in paths)
    with open(paths[0], newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    start = rows.index(["Peak table"])
    header = rows[start + 1]
    assert header[:4] == ["Peak", "Ve (ml)", "Kav", "MW (kDa)"]
    peaks = []
    for r in rows[start + 2:]:
        if not r:
            break
        peaks.append(r)
    assert len(peaks) == 7
    assert any(r[:1] == ["R squared"] for r in rows)


# ---- 0.2: several standards runs, fit types, Rs, S, fractions ---------------
STANDARDS_2 = os.path.join(DATA, "2026_Dec_22_121334_CalbII.csv")
BLUE_DEXTRAN_2 = os.path.join(DATA, "2026_Dec_22_151658_BluDexII.csv")


def assign(c, run, ve, name):
    i = next(i for i, r in enumerate(c.rows) if r["run"] == run and abs(r["Ve"] - ve) < 0.05)
    c.table.cellWidget(i, 3).setCurrentText(name)


def test_roles_guess_void_from_name(window):
    roles = {e.label: e.role for e in window.ws.runs}
    assert roles["2026_Dec_20_122409_BluDex"] == "void"
    assert roles["2026_Dec_19_132321_Calb"] == ""


def test_two_days_of_standards(window, app):
    window.open_runs([STANDARDS_2, BLUE_DEXTRAN_2])
    build_calibration(window, app)                        # Dec 19 mix: auto-assigned
    set_role(window, "2026_Dec_22_121334_CalbII", "standards")
    app.processEvents()
    c = window.cal_tab
    run2 = "2026_Dec_22_121334_CalbII"
    # Dec 22 standards use the Dec 22 Blue Dextran; Dec 19 has none that day, so the mean
    v0_2 = {r["run"]: r["V0"] for r in c.rows}
    bd2 = next(e for e in window.ws.runs if e.label == "2026_Dec_22_151658_BluDexII")
    assert v0_2[run2] == pytest.approx(float(bd2.result.peaks["Ve_ml"].iloc[0]))
    for ve, name in ((12.82, "Thyroglobulin"), (15.497, "beta-Amylase"), (18.208, "Carbonic anhydrase")):
        assign(c, run2, ve, name)
    app.processEvents(); app.processEvents()
    cal = window.ws.calibration
    g = cal.grouped()
    assert len(g) == 7 and int(g.loc[g["standard"] == "Thyroglobulin", "n"].iloc[0]) == 2
    assert cal.fit_type == "linear" and cal.r_squared > 0.95
    lin_r2 = cal.r_squared
    c.fit_type.setCurrentIndex(1)                        # 2nd order
    app.processEvents()
    assert window.ws.calibration.fit_type == "quadratic"
    assert window.ws.calibration.r_squared >= lin_r2
    assert window.ws.calibration.rs_coeffs is not None   # Rs fit on by default
    assert set(window.ws.calibration.conditions["standards_runs"]) == {"2026_Dec_19_132321_Calb", run2}


def test_rs_and_siegel_monty(window, app):
    build_calibration(window, app)
    rows = window.ws.peak_rows()
    r = rows[1]
    assert np.isfinite(r["Rs_nm"]) and r["in_range"]
    window.set_s_value(r["Ve_ml"], 7.4)
    app.processEvents()
    r = window.ws.peak_rows()[1]
    assert r["S"] == 7.4 and r["M_SM_kDa"] > 50 and 1.0 < r["f_fmin"] < 3.0
    # the peak past Vt gets no MW or Rs, and says so
    last = window.ws.peak_rows()[-1]
    assert np.isnan(last["MW_kDa"]) and "outside calibration" in last["note"]


def test_fractions_tab(window, app):
    f = window.frac_tab
    assert f.table.rowCount() > 20
    assert f.table.item(0, 4).text() == ""                # no E yet, no mg/ml
    f.e.setValue(1.0)
    app.processEvents()
    assert window.ws.active_entry().abs_01pct == 1.0
    assert float(f.table.item(0, 4).text()) == pytest.approx(
        float(window.ws.fraction_rows()["mg_ml"].iloc[0]), abs=0.001)
    assert "µg" in f.summary.text()
    peak_ug = window.ws.peak_rows()[0]["ug"]
    assert peak_ug > 0
    # delay change shifts the tubes and is remembered
    start = float(window.ws.fraction_rows()["start_ml"].iloc[1])
    f.delay.setValue(0.5)
    app.processEvents()
    assert float(window.ws.fraction_rows()["start_ml"].iloc[1]) == pytest.approx(start - 0.288, abs=1e-6)
    assert float(window.store.value("fractions/delay_ml")) == 0.5


def test_flow_mismatch_warning(window, app):
    build_calibration(window, app)
    window.ws.calibration.conditions["flow_ml_min"] = 0.75
    window.update_warnings()
    assert window.cal_label.text().startswith("⚠")


def test_asls_draws_baseline(window, app):
    window.peaks_tab.baseline.setChecked(True)
    window.reprocess()
    app.processEvents()
    names = [it.name() for it in window.plot.plotItem.listDataItems()]
    assert "Baseline" in names


def test_old_calibration_file_loads(window, app):
    path = os.path.join(os.path.dirname(HERE), "columns", "superose6_increase_10-300_2026-12.json")
    window.cal_tab.load(path)
    app.processEvents()
    cal = window.ws.calibration
    assert cal.fitted and cal.kav_min is not None
    assert window.peaks_tab.table.rowCount() == 7


def test_loaded_file_keeps_its_v0_until_standards_chosen(app, tmp_path):
    """A saved calibration opened at start-up is not changed by opening a void run;
    marking a run as Standards switches the tab to a new calibration from the runs."""
    path = os.path.join(os.path.dirname(HERE), "columns", "superose6_increase_10-300_2026-12.json")
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    store.setValue("calibration_file", path)
    w = MainWindow(store)
    saved = w.ws.calibration
    v0_file, r2_file = saved.V0_ml, saved.r_squared
    w.open_runs([STANDARDS, BLUE_DEXTRAN_2])            # a void run from another day
    app.processEvents()
    assert w.cal_tab.source == "file"
    assert w.ws.calibration.V0_ml == pytest.approx(v0_file)
    assert w.ws.calibration.r_squared == pytest.approx(r2_file)
    assert "Showing the saved file" in w.cal_tab.info.text()
    assert w.ws.calibration_path == path and "unsaved" not in w.cal_label.text()
    set_role(w, "2026_Dec_19_132321_Calb", "standards")
    app.processEvents()
    assert w.cal_tab.source == "runs"
    assert all(r["run"] == "2026_Dec_19_132321_Calb" for r in w.cal_tab.rows)
    w.close()


def test_fraction_ticks_are_vertical(window, app):
    import pyqtgraph as pg
    ticks = [it for it in window.plot.plotItem.items if isinstance(it, pg.PlotCurveItem)
             and it.opts.get("connect") == "pairs"]
    assert len(ticks) == 1
    x, y = ticks[0].getData()
    assert np.allclose(x[0::2], x[1::2])                # each tick starts and ends at the same volume


def test_mw_labels_stay_in_view(window, app):
    build_calibration(window, app)
    window.axis.setCurrentIndex(1)
    app.processEvents()
    window.show_mw.setChecked(True)                      # redraws keeping the zoom
    app.processEvents()
    y_top = window.plot.plotItem.vb.viewRange()[1][1]
    assert window.plot._label_top <= y_top + 1e-9


def test_zero_and_step_selectors(app, tmp_path):
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    w = MainWindow(store)
    w.open_runs([os.path.join(DATA, "2026_Dec_28_174558_multistep.csv")])
    app.processEvents(); app.processEvents()
    e, pt = w.ws.active_entry(), w.peaks_tab
    assert e.peak_steps == (2,)                                   # equilibration step not searched
    assert pt.zero.currentText() == "Injection" and pt.steps.currentText() == "Step 2: INJECT"
    assert "0 = injection" in w.plot.getAxis("bottom").labelText
    assert [round(r["Ve_ml"], 2) for r in w.ws.peak_rows()] == [8.23]
    assert w.plot.plotItem.vb.viewRange()[0][0] < -2.5             # equilibration (before injection) in view
    pt.zero.setCurrentIndex(pt.zero.findText("Start of run"))
    app.processEvents(); app.processEvents()
    assert [round(r["Ve_ml"], 2) for r in w.ws.peak_rows()] == [10.73]
    pt.steps.setCurrentIndex(pt.steps.findText("Step 1: LOAD"))
    app.processEvents(); app.processEvents()
    assert w.ws.peak_rows() == []                                  # nothing eluted before injection
    lines = [it for it in w.plot.plotItem.items if isinstance(it, pg.InfiniteLine)]
    assert {round(l.value(), 2) for l in lines} >= {0.0, 2.5, 17.5, 27.5}   # step lines, run-start scale
    w.close()


def test_open_its_runs(app, tmp_path, monkeypatch):
    """0.3.1 - a loaded calibration opens the runs it was made from, found in
    FPLC_GUI's <run>/<run>.csv layout; an old file without run names says so."""
    import json, shutil
    from PySide6.QtWidgets import QMessageBox
    from app.calibration_tab import find_run_file
    runs = tmp_path / "FPLC_Run_Data"
    for label in ("2026_Dec_19_132321_Calb", "2026_Dec_20_122409_BluDex"):
        (runs / label).mkdir(parents=True)
        for suffix in (".csv", "_run_notes.csv"):
            shutil.copy(os.path.join(HERE, "data", label + suffix), runs / label / (label + suffix))
    assert find_run_file("2026_Dec_19_132321_Calb", [str(runs)]).endswith("Calb/2026_Dec_19_132321_Calb.csv")
    assert find_run_file("2026_Dec_19_132321_Calb", [str(tmp_path)]) is not None     # one level deeper
    assert find_run_file("nope", [str(runs)]) is None
    src = os.path.join(os.path.dirname(HERE), "columns", "superose6_increase_10-300_2026-12.json")
    d = json.load(open(src))
    for st in d["standards"]:
        st["run"] = "2026_Dec_19_132321_Calb"
    d["conditions"] = {"void_runs": ["2026_Dec_20_122409_BluDex"], "standards_runs": ["2026_Dec_19_132321_Calb"]}
    cal_path = tmp_path / "cal.json"
    cal_path.write_text(json.dumps(d))
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    store.setValue("run_dir", str(runs))
    w = MainWindow(store)
    w.cal_tab.load(str(cal_path))
    assert "Standards runs:\n  2026_Dec_19_132321_Calb" in w.cal_tab.info.text()
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    w.cal_tab.open_calibration_runs()
    app.processEvents()
    assert [e.label for e in w.ws.runs] == ["2026_Dec_20_122409_BluDex", "2026_Dec_19_132321_Calb"]
    assert w.cal_tab.source == "file" and not shown            # roles left at "—", file kept
    w.cal_tab.open_calibration_runs()                          # already open: nothing added
    assert len(w.ws.runs) == 2
    old = dict(d, conditions={}, standards=[dict(st, run="") for st in d["standards"]])
    (tmp_path / "old.json").write_text(json.dumps(old))
    w.cal_tab.load(str(tmp_path / "old.json"))                 # 0.1 file: no run names
    w.cal_tab.open_calibration_runs()
    assert shown and "does not name" in shown[-1]


def test_step_labels_tidy(app, tmp_path):
    """0.3.2 - a step label whose line is out of view is hidden, and none overlaps the legend."""
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    w = MainWindow(store); w.resize(1024, 768); w.show()
    w.open_runs([os.path.join(DATA, "2026_Dec_28_122948_UNKNWN.csv")])
    w.plot.plotItem.vb.setRange(xRange=(-0.2, 30.2), padding=0)
    for _ in range(4):
        app.processEvents()
    lines = {round(l.value(), 1): l for l, _ in w.plot._step_lines}
    assert not lines[-2.5].label.isVisible()
    legend = w.plot.legend.sceneBoundingRect()
    for v in (0.0, 30.0):
        lab = lines[v].label
        assert lab.isVisible() and not lab.sceneBoundingRect().intersects(legend)
        assert w.plot.plotItem.vb.sceneBoundingRect().contains(lab.sceneBoundingRect())
