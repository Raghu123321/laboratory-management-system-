import os
import sys

import env_config  # noqa: F401 — loads .env before reading DATA_DIR

# ============================================================
# Determine the root directory of the application
# sys.executable = path to the exe when running as a packaged app
# __file__       = path to the .py file during normal development
# ============================================================
if getattr(sys, 'frozen', False):
    # Running inside a PyInstaller executable
    BASE_DIR = os.path.dirname(sys.executable)
    FRONTEND_DIR = os.path.join(sys._MEIPASS, "frontend")
else:
    # Running in a normal development environment (project root folder)
    BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
    BASE_DIR = os.path.dirname(BACKEND_DIR)
    FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

# ============================================================
# Data directory — override with DATA_DIR env var on Render
# ============================================================
DATA_DIR = os.environ.get("DATA_DIR") or os.path.join(BASE_DIR, "LapData")

# Database settings
DB_NAME = os.path.join(DATA_DIR, "lap.db")
DATABASE_URL = env_config.DATABASE_URL

# ============================================================
# Frontend file paths (templates & static assets)
# Inside the exe these live in _internal/frontend/...
# ============================================================
TEMPLATE_DIR = os.path.join(FRONTEND_DIR, "templates")
STATIC_DIR = os.path.join(FRONTEND_DIR, "static")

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