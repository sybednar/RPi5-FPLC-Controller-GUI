#data_logger.py ver 0.5.1
#ver 0.5.1 - per-run folder restructuring (Stage 4b): each run gets its own
#subfolder under FPLC_Run_Data/<run_id>/ instead of all runs sharing one flat
#Scanning_log_files/ folder. The folder (and a fresh data_temp.csv inside it)
#is created once, at the start of a run, via start_new_run() - not reactively
#after the previous run ends. discard_run() deletes the whole subfolder when
#the user declines to save.
import os
import csv
import shutil
from datetime import datetime
import pyqtgraph as pg
from pyqtgraph import exporters

class DataLogger:
    def __init__(self, basepath, metadata_fieldnames, data_fieldnames):
        self.basepath = basepath
        self.metadata_fieldnames = metadata_fieldnames
        self.data_fieldnames = data_fieldnames
        self.metadata_written = False
        self.run_dir = None  # set by start_new_run() at the start of each run

    def start_new_run(self, run_id):
        """Call once, at the start of a new run (Run_Method clicked), before
        any data is logged. run_id should be the same identifier used for
        the run's CSV/PNG/run-notes names (self.run_id in gui.py)."""
        self.run_dir = os.path.join(self.basepath, 'FPLC_Run_Data', run_id)
        os.makedirs(self.run_dir, exist_ok=True)
        self.metadata_written = False
        with open(os.path.join(self.run_dir, 'data_temp.csv'), 'w', encoding='utf-8') as csvfile:
            csvwriter = csv.DictWriter(csvfile, fieldnames=self.data_fieldnames + self.metadata_fieldnames)
            csvwriter.writeheader()

    def write_metadata(self, metadata):
        with open(os.path.join(self.run_dir, 'data_temp.csv'), 'a', encoding='utf-8') as csvfile:
            csvwriter = csv.DictWriter(csvfile, fieldnames=self.data_fieldnames + self.metadata_fieldnames)
            if not self.metadata_written:
                csvwriter.writerow(metadata)
                self.metadata_written = True

    def append_data_row(self, data_row):
        with open(os.path.join(self.run_dir, 'data_temp.csv'), 'a', encoding='utf-8') as csvfile:
            csvwriter = csv.DictWriter(csvfile, fieldnames=self.data_fieldnames + self.metadata_fieldnames)
            csvwriter.writerow(data_row)

    def write_run_notes(self, notes_dict, timestamp):
        notes_path = os.path.join(self.run_dir, f"{timestamp}_run_notes.csv")

        # Separate Run Method from Other Notes
        other_notes = notes_dict.get("Other_Notes", "")
        run_method = ""
        if "Run Method:" in other_notes:
            parts = other_notes.split("Run Method:", 1)
            notes_dict["Other_Notes"] = parts[0].strip()
            run_method = "Run Method:\n" + parts[1].strip()
        notes_dict["Run_Method"] = run_method

        with open(notes_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["Field", "Value"])
            for key, value in notes_dict.items():
                writer.writerow([key, value])
                if key == "Other_Notes":
                    writer.writerow([])
        print(f"Run notes written to {notes_path}")

    def save_final_csv_and_plot(self, plot_widget, timestamp):
        temp_csv = os.path.join(self.run_dir, 'data_temp.csv')
        if os.path.exists(temp_csv):
            fileDateTime = timestamp + ".csv"
            plotDateTime = timestamp + ".png"

            os.rename(temp_csv, os.path.join(self.run_dir, fileDateTime))
            print('CSV File saved as', os.path.join(self.run_dir, fileDateTime))
            exporter = pg.exporters.ImageExporter(plot_widget.scene())
            exporter.export(os.path.join(self.run_dir, plotDateTime))
            print(f"Plot saved as {os.path.join(self.run_dir, plotDateTime)}")
        else:
            print("Error: data_temp.csv not found.")
        # ver 0.4.7.2 - once a run is successfully saved, it's no longer "the
        # current run" - clear run_dir so a later, unrelated discard_run()
        # call (from Plot View's exit dialog, or Peak_ID) can't delete it.
        self.run_dir = None
        self.metadata_written = False


    def discard_run(self):
        """Call when the user declines to save (SaveDialog rejected) - removes
        the whole per-run folder, including data_temp.csv and the run_notes
        file already written at run start, rather than leaving it orphaned."""
        if self.run_dir and os.path.exists(self.run_dir):
            shutil.rmtree(self.run_dir, ignore_errors=True)
            print(f"Run discarded - removed {self.run_dir}")
        self.run_dir = None
        self.metadata_written = False