"""
Central environment-based configuration loader.

Precedence (highest to lowest):
1. OS environment variables (e.g. Render dashboard Environment Variables)
2. Local `.env` file at the project root (gitignored)
3. Optional local `backend/client_config.py` (gitignored, legacy desktop setups)
4. Safe built-in defaults
"""

import os

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)


def _load_dotenv_file(path):
    """Parse a simple KEY=VALUE .env file without extra dependencies."""
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if not key:
                    continue
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                    value = value[1:-1]
                os.environ.setdefault(key, value)
    except Exception:
        pass


# Load `.env` from project root (and fallback `backend/.env` if present)
_load_dotenv_file(os.path.join(_PROJECT_ROOT, ".env"))
_load_dotenv_file(os.path.join(_BACKEND_DIR, ".env"))

try:
    import client_config as _client_config
except ImportError:
    _client_config = None


def _get_str(name, default=""):
    if name in os.environ:
        return os.environ[name]
    if _client_config is not None and hasattr(_client_config, name):
        val = getattr(_client_config, name)
        return "" if val is None else str(val)
    return default


def _get_bool(name, default=False):
    if name in os.environ:
        raw = os.environ[name].strip().lower()
        if raw in ("1", "true", "yes", "on"):
            return True
        if raw in ("0", "false", "no", "off"):
            return False
    if _client_config is not None and hasattr(_client_config, name):
        return bool(getattr(_client_config, name))
    return default


# Lab branding
LAB_NAME_EN = _get_str("LAB_NAME_EN", "Laboratory System")
LAB_NAME_AR = _get_str("LAB_NAME_AR", "")
LAB_SUBTITLE = _get_str("LAB_SUBTITLE", "Diagnostics & Labs")
LAB_TAGLINE = _get_str("LAB_TAGLINE", "Your Health, Our Priority")
LAB_FOOTER_TAGLINE = _get_str("LAB_FOOTER_TAGLINE", "Stay Healthy... Stay Happy...")
LAB_PHONE = _get_str("LAB_PHONE", "")
LAB_EMAIL = _get_str("LAB_EMAIL", "")
LAB_ADDRESS = _get_str("LAB_ADDRESS", "")
LAB_LICENSE = _get_str("LAB_LICENSE", "")
LAB_LICENSE_EN = _get_str("LAB_LICENSE_EN", "")
PRIMARY_COLOR = _get_str("PRIMARY_COLOR", "#0B3566")
APP_NAME = _get_str("APP_NAME", "Laboratory System")

# QR Code & Digital Signature defaults (can also be overridden in LapData/lab_settings.json)
QR_ENABLED = _get_bool("QR_ENABLED", True)
SHOW_SIGNATURE = _get_bool("SHOW_SIGNATURE", True)
SIGNATORY_NAME = _get_str("SIGNATORY_NAME", "")
SIGNATORY_TITLE = _get_str("SIGNATORY_TITLE", "")
SIGNATURE_IMAGE_PATH = _get_str("SIGNATURE_IMAGE_PATH", "")
STAMP_IMAGE_PATH = _get_str("STAMP_IMAGE_PATH", "")

# Optional Cloud Storage for online PDF QR links ("none", "supabase", or "r2")
CLOUD_PROVIDER = _get_str("CLOUD_PROVIDER", "none")
SUPABASE_URL = _get_str("SUPABASE_URL", "")
SUPABASE_KEY = _get_str("SUPABASE_KEY", "")
SUPABASE_BUCKET = _get_str("SUPABASE_BUCKET", "lab-reports")
R2_ENDPOINT_URL = _get_str("R2_ENDPOINT_URL", "")
R2_ACCESS_KEY_ID = _get_str("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = _get_str("R2_SECRET_ACCESS_KEY", "")
R2_BUCKET = _get_str("R2_BUCKET", "")
R2_PUBLIC_BASE_URL = _get_str("R2_PUBLIC_BASE_URL", "")

# Optional runtime overrides
SECRET_KEY = _get_str("SECRET_KEY", "")

# Optional PostgreSQL connection string (e.g. Supabase Session Pooler URI)
# When set, all patients, reports, doctors, results, and templates are stored
# in PostgreSQL so local and Render share the exact same live database.
DATABASE_URL = _get_str("DATABASE_URL", "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]
