"""Colours, sizes and style shared by the analysis window.

Sized for the GUI Pi's 15-inch touchscreen (1024 x 768): controls at least
40 px tall so they can be tapped, text large enough to read at arm's length.
Dark background to match FPLC_GUI.
"""
TOUCH_HEIGHT = 40          # px, minimum height of buttons and spin boxes
BASE_FONT_PT = 11

# Run colours on a black background, first one FPLC_GUI's cyan; the rest
# from the Okabe-Ito colour-blind-safe set, lightened where needed.
RUN_COLOURS = ["#00FFFF", "#E69F00", "#5FD35F", "#F0E442", "#CC79A7",
               "#FF7F50", "#A0C4FF", "#FFFFFF"]
FRACTION_COLOUR = "#FF00FF"   # FPLC_GUI's magenta
PUMPB_COLOUR = "#FF5555"
MARKER_COLOUR = "#FFFFFF"
GUIDE_COLOUR = "#9A9A9A"      # V0 / Vt lines
SELECT_COLOUR = "#FFD700"
RAW_COLOUR = "#7A7A7A"        # trace before baseline removal, and the baseline
STEP_COLOUR = "#8C8C8C"       # method step lines (0.3)

STYLE = f"""
QWidget {{ font-size: {BASE_FONT_PT}pt; }}
QPushButton, QToolButton, QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit {{
    min-height: {TOUCH_HEIGHT - 8}px; padding: 2px 8px;
}}
QCheckBox::indicator, QRadioButton::indicator {{ width: 20px; height: 20px; }}
QCheckBox::indicator {{ border: 2px solid #AAAAAA; border-radius: 3px; background: #1E1E1E; }}
QCheckBox::indicator:checked {{ background: #3FA0E0; border-color: #DDDDDD; }}
QCheckBox::indicator:disabled {{ border-color: #555555; }}
QTabBar::tab {{ min-height: {TOUCH_HEIGHT - 6}px; min-width: 110px; padding: 2px 12px; }}
QTableWidget {{ gridline-color: #444; }}
QHeaderView::section {{ padding: 2px 4px; }}
"""


def apply(app) -> None:
    """Fusion style with a dark palette, the same on the Pi and a Mac/PC."""
    from PySide6.QtGui import QColor, QPalette
    app.setStyle("Fusion")
    p = QPalette()
    dark, base, text = QColor("#2B2B2B"), QColor("#1E1E1E"), QColor("#EEEEEE")
    for role, colour in [(QPalette.Window, dark), (QPalette.WindowText, text),
                         (QPalette.Base, base), (QPalette.AlternateBase, dark),
                         (QPalette.Text, text), (QPalette.Button, QColor("#3A3A3A")),
                         (QPalette.ButtonText, text), (QPalette.ToolTipBase, dark),
                         (QPalette.ToolTipText, text), (QPalette.Highlight, QColor("#2F6F9F")),
                         (QPalette.HighlightedText, QColor("#FFFFFF"))]:
        p.setColor(role, colour)
    p.setColor(QPalette.Disabled, QPalette.Text, QColor("#777777"))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#777777"))
    app.setPalette(p)
    app.setStyleSheet(STYLE)


def run_colour(i: int) -> str:
    return RUN_COLOURS[i % len(RUN_COLOURS)]
