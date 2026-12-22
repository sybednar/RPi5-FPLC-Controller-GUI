"""Start the analysis window:   python -m app [run.csv ...]   (from the analysis/ folder)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main_window import main  # noqa: E402

sys.exit(main())
