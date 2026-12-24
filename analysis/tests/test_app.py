"""Window tests, run without a screen (Qt 'offscreen').

    python -m pytest tests          (from the analysis/ folder)

Skipped where PySide6 or pyqtgraph is not installed.
"""
import csv
import os
import sys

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


def build_calibration(w, app):
    c = w.cal_tab
    c.v0_run.setCurrentIndex(c.v0_run.findText("2026_Dec_20_122409_BluDex"))
    c._v0_run_chosen()
    c.std_run.setCurrentIndex(c.std_run.findText("2026_Dec_19_132321_Calb"))
    c.rebuild_rows(from_run=True)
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
                            [Standard(s.name, mw[s.name], s.Ve_ml) for s in cal.standards]).fit()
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
