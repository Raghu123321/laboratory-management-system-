import os
import sys

# ============================================================
# Determine the root directory of the application
# sys.executable = path to the exe when running as a packaged app
# __file__       = path to the .py file during normal development
# ============================================================
if getattr(sys, 'frozen', False):
    # Running inside a PyInstaller executable
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # Running in a normal development environment
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ============================================================
# Data directory — beside the exe, separate from the application
# ============================================================
DATA_DIR = os.path.join(BASE_DIR, "LapData")

# Database settings
DB_NAME = os.path.join(DATA_DIR, "lap.db")

# ============================================================
# Static file paths
# Inside the exe these live in _internal/static/...
# ============================================================
if getattr(sys, 'frozen', False):
    STATIC_DIR = os.path.join(sys._MEIPASS, "static")
else:
    STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

FONT_PATH = os.path.join(STATIC_DIR, "fonts", "Arial.ttf")
HEADER_IMAGE_PATH = os.path.join(STATIC_DIR, "img", "header.png")
REPORT_ASSETS_DIR = os.path.join(STATIC_DIR, "img", "report_assets")
PDF_OUTPUT_DIR = os.path.join(DATA_DIR, "pdf_reports")

# Flask settings
DEBUG_MODE = False
USE_RELOADER = False

# Create directories automatically
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(PDF_OUTPUT_DIR, exist_ok=True)