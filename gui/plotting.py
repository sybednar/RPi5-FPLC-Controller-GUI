#plotting.py ver 0.5.1
#ver 0.7.3 (GUI) - method steps: dashed vertical line and label at the start of each step and
#at the end of the method (step_marks_from_sequence / step_marks_from_notes / draw_step_lines);
#update_plot() takes step_marks and, with them, shows the whole method's volume on the x-axis
#adding plotting of pumpB percent
#set chan2 to false;not visible 
import csv
import os
import re
import pyqtgraph as pg

STEP_LINE_COLOUR = "#9A9A9A"


def step_marks_from_sequence(method_sequence):
    """Steps of a method as the Method Editor holds them -> list of dicts with the run volume
    where each starts and ends (the run's own volume scale, from the start of the run)."""
    marks, start = [], 0.0
    for i, step in enumerate(method_sequence, start=1):
        try:
            vol = float(step.get("Run Volume (ml)", 0) or 0)
        except (TypeError, ValueError):
            vol = 0.0
        marks.append({"step": i, "start": start, "end": start + vol,
                      "valve": str(step.get("System Valve", "")),
                      "mode": str(step.get("Pump Mode", "Isocratic")),
                      "uv": str(step.get("Monitor", "UV_OFF")) == "UV_ON"})
        start += vol
    return marks


_STEP_RE = re.compile(r"Step\s+(\d+):(.*?)(?=Step\s+\d+:|$)", re.S)


def step_marks_from_notes(csv_path):
    """Same list rebuilt from the method saved in <run>_run_notes.csv next to a run file
    (written at the start of every run). [] if there are no notes or no method in them."""
    notes_path = os.path.splitext(csv_path)[0] + "_run_notes.csv"
    if not os.path.exists(notes_path):
        return []
    text = ""
    try:
        with open(notes_path, newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) >= 2 and "Run Method" in row[1]:
                    text += row[1] + "\n"
    except OSError:
        return []
    seq = []
    for _, body in _STEP_RE.findall(text):
        def field(name, default=""):
            m = re.search(re.escape(name) + r":\s*([^,\n]+)", body)
            return m.group(1).strip() if m else default
        seq.append({"System Valve": field("System Valve"), "Run Volume (ml)": field("Run Volume (ml)", "0"),
                    "Pump Mode": field("Pump Mode", "Isocratic"), "Monitor": field("Monitor", "UV_OFF")})
    return step_marks_from_sequence(seq)


def draw_step_lines(plot_widget, step_marks):
    """Dashed line + label at the start of each step and a line at the end of the method."""
    if not step_marks:
        return
    pen = pg.mkPen(color=STEP_LINE_COLOUR, width=1, style=pg.QtCore.Qt.DashLine)
    total = max(step_marks[-1]["end"], 1e-9)
    level, prev_start = 0, None
    for m in step_marks:
        # a step that starts close to the previous one gets its label one row lower,
        # so short steps (e.g. a 2.5 ml equilibration) don't print over each other
        if prev_start is not None and (m["start"] - prev_start) < 0.15 * total:
            level = (level + 1) % 3
        else:
            level = 0
        prev_start = m["start"]
        label = f"{m['step']} {m['valve']}"
        if m["mode"].lower().startswith("grad"):
            label += " grad."
        if not m["uv"]:
            label += " (UV off)"
        line = pg.InfiniteLine(pos=m["start"], angle=90, pen=pen, movable=False, label=label,
                               labelOpts={"position": 0.97 - 0.07 * level, "color": STEP_LINE_COLOUR,
                                          "anchors": [(0, 0), (0, 0)]})
        plot_widget.addItem(line, ignoreBounds=True)
    end = pg.InfiniteLine(pos=step_marks[-1]["end"], angle=90, pen=pen, movable=False)
    plot_widget.addItem(end, ignoreBounds=True)

def create_plot_widget(parent):
    """
    Initializes and returns a pyqtgraph PlotWidget with default labels and ranges.
    """
    plot_widget = pg.PlotWidget(parent)
    plot_widget.setLabel('left', 'AU_280nm')
    plot_widget.setLabel('bottom', 'Volume (ml)')
    plot_widget.setYRange(0, 0.2)
    plot_widget.setXRange(0, 20)
    
    plot_widget.setStyleSheet("border: 1px solid white;")
    return plot_widget

def update_plot(plot_widget, elapsed_time_data, eluate_volume_data,
        chan1_AU280_data, chan2_data, frac_mark_data,
        run_volume, max_y_value, pumpB_percent_data=None, show_chan2=False, step_marks=None):
    """
    Updates the plot with new data and autoscales the Y-axis if needed.
    show_chan2=False hides the Chan2 trace and legend entry - set True once
    a second monitor (e.g. a conductivity meter) is actually wired to Chan2.
    """
    plot_widget.clear()

    pen_chan1_AU280 = pg.mkPen(color='c', width=2)# Cyan
    pen_chan2 = pg.mkPen(color='y', width=2)# Yellow
    pen_frac_mark = pg.mkPen(color='m', width=2)# Magenta

    curve1 = plot_widget.plot(eluate_volume_data, chan1_AU280_data, pen=pen_chan1_AU280, name='AU_280', connect='finite')
    if show_chan2:
        curve2 = plot_widget.plot(eluate_volume_data, chan2_data, pen=pen_chan2, name='Chan2', connect='finite')
    curve3 = plot_widget.plot(eluate_volume_data, frac_mark_data, pen=pen_frac_mark, name='Fraction', connect='finite')

    # --- Legend ---
    if not plot_widget.plotItem.legend:
        legend = plot_widget.addLegend(offset=(-10, 32))  # ver 0.7.3 - top right: step labels sit at the top left
    else:
        plot_widget.plotItem.legend.clear()  # Prevent duplicate entries

    plot_widget.plotItem.legend.addItem(curve1, 'AU_280')
    if show_chan2:
        plot_widget.plotItem.legend.addItem(curve2, 'Chan2')
    plot_widget.plotItem.legend.addItem(curve3, 'Fraction')

    # Set X-axis range: the whole method when its steps are known (ver 0.7.3), so the
    # chromatogram sits where it was run and UV-off steps show as empty space
    if step_marks:
        draw_step_lines(plot_widget, step_marks)
        run_volume = max(run_volume, step_marks[-1]["end"])
    plot_widget.setXRange(0, run_volume)

    # Autoscale Y-axis based on max AU_280 value
    if chan1_AU280_data:
        finite_chan1 = [v for v in chan1_AU280_data if v == v]  # drop NaN gap markers (NaN != NaN)
        if finite_chan1:
            max_chan1 = max(finite_chan1)
            new_max_y = max_chan1 * 1.1  # Add 10% headroom
            if new_max_y > max_y_value:
                max_y_value = new_max_y
    plot_widget.setYRange(0, max_y_value)
    
    
    # Secondary Y-axis for PumpB %
    if pumpB_percent_data and any(p > 0 for p in pumpB_percent_data):
        try:
            if not hasattr(plot_widget, 'right_axis') or plot_widget.right_axis is None:
                right_axis = pg.ViewBox()
                plot_widget.scene().addItem(right_axis)
                plot_widget.getPlotItem().showAxis('right')
                plot_widget.getPlotItem().getAxis('right').linkToView(right_axis)
                plot_widget.getPlotItem().getAxis('right').setLabel('PumpB %', units='%')
                right_axis.setXLink(plot_widget)
                plot_widget.right_axis = right_axis
                plot_widget.getPlotItem().getAxis('right').setRange(0, 100)
                plot_widget.right_axis.setYRange(0, 100)  
            
            if hasattr(plot_widget, 'right_axis') and plot_widget.right_axis is not None:
                plot_widget.right_axis.clear()

            pen_pumpB = pg.mkPen(color='r', width=2, style=pg.QtCore.Qt.DashLine)
            curve_pumpB = pg.PlotCurveItem(x=eluate_volume_data, y=pumpB_percent_data, pen=pen_pumpB, name='PumpB %', connect='finite')
            plot_widget.right_axis.addItem(curve_pumpB)
            plot_widget.plotItem.legend.addItem(curve_pumpB, 'PumpB %')

            def update_views():
                if hasattr(plot_widget, 'right_axis') and plot_widget.right_axis is not None:
                    plot_widget.right_axis.setGeometry(plot_widget.getPlotItem().vb.sceneBoundingRect())
                    plot_widget.right_axis.linkedViewChanged(plot_widget.getPlotItem().vb, plot_widget.right_axis.XAxis)

            plot_widget.getPlotItem().vb.sigResized.connect(update_views)

        except Exception as e:
            print(f"Error updating PumpB axis: {e}")


    return max_y_value# Return updated max_y_value for tracking

