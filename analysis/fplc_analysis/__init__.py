"""fplc_analysis: processing and analysis of FPLC_GUI chromatography runs.

No screen code here, so it runs on the GUI Pi, a laptop or a test server alike.

    from fplc_analysis import load_run, analyse, Settings
    run = load_run("2026_Dec_19_132321_Calb.csv")
    result = analyse(run, Settings(min_prominence=0.003))
    print(result.peaks)
"""
from .calibration import ColumnCalibration, Standard, match_standards, run_date, void_volume
from .fractions import FractionSettings, baseline_offset, fraction_table, peak_amounts
from .io import (Run, load_run, read_run_notes, method_steps, step_name,
                 ZERO_INJECTION, ZERO_RUN, ZERO_STEP, ZERO_MANUAL)
from .peaks import Result, Settings, analyse, process, limit_to_steps
from .standards import ProteinStandard, frictional_ratio, load_standards, siegel_monty_mass

__version__ = "0.3.2"

__all__ = ["Run", "load_run", "read_run_notes", "Settings", "Result", "analyse", "process",
           "ColumnCalibration", "Standard", "match_standards", "void_volume", "run_date",
           "FractionSettings", "fraction_table", "peak_amounts", "baseline_offset",
           "ProteinStandard", "load_standards", "siegel_monty_mass", "frictional_ratio", "__version__",
           "method_steps", "step_name", "limit_to_steps",
           "ZERO_INJECTION", "ZERO_RUN", "ZERO_STEP", "ZERO_MANUAL"]
