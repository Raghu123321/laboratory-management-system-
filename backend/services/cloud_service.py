"""
===============================================
services/cloud_service.py
Hybrid QR payload + optional cloud PDF uploader
===============================================
Supports:
- Offline verification summary QR (default, works with zero setup & no internet)
- Optional Supabase Storage upload (zero extra dependencies via urllib)
- Optional Cloudflare R2 upload (if boto3 is installed & R2 credentials are set)

Settings are read from `LapData/lab_settings.json` first (if present),
falling back to `client_config.py`.
"""

import hashlib
import json
import os
import secrets
import urllib.error
import urllib.request

import env_config as client_config
from config import DATA_DIR

SETTINGS_JSON_PATH = os.path.join(DATA_DIR, "lab_settings.json")


def load_lab_settings():
    """Merge defaults from client_config.py with optional overrides in LapData/lab_settings.json."""
    defaults = {
        "lab_name_en": getattr(client_config, "LAB_NAME_EN", "Laboratory System"),
        "lab_subtitle": getattr(client_config, "LAB_SUBTITLE", "Diagnostics & Labs"),
        "lab_tagline": getattr(client_config, "LAB_TAGLINE", "Your Health, Our Priority"),
        "lab_footer_tagline": getattr(client_config, "LAB_FOOTER_TAGLINE", "Stay Healthy... Stay Happy..."),
        "lab_phone": getattr(client_config, "LAB_PHONE", ""),
        "lab_email": getattr(client_config, "LAB_EMAIL", ""),
        "lab_address": getattr(client_config, "LAB_ADDRESS", ""),
        "lab_license_en": getattr(client_config, "LAB_LICENSE_EN", ""),
        "qr_enabled": getattr(client_config, "QR_ENABLED", True),
        "show_signature": getattr(client_config, "SHOW_SIGNATURE", True),
        "signatory_name": getattr(client_config, "SIGNATORY_NAME", ""),
        "signatory_title": getattr(client_config, "SIGNATORY_TITLE", ""),
        "signature_image_path": getattr(client_config, "SIGNATURE_IMAGE_PATH", ""),
        "stamp_image_path": getattr(client_config, "STAMP_IMAGE_PATH", ""),
        "cloud_provider": getattr(client_config, "CLOUD_PROVIDER", "none"),
        "supabase_url": getattr(client_config, "SUPABASE_URL", ""),
        "supabase_key": getattr(client_config, "SUPABASE_KEY", ""),
        "supabase_bucket": getattr(client_config, "SUPABASE_BUCKET", "lab-reports"),
        "r2_endpoint_url": getattr(client_config, "R2_ENDPOINT_URL", ""),
        "r2_access_key_id": getattr(client_config, "R2_ACCESS_KEY_ID", ""),
        "r2_secret_access_key": getattr(client_config, "R2_SECRET_ACCESS_KEY", ""),
        "r2_bucket": getattr(client_config, "R2_BUCKET", ""),
        "r2_public_base_url": getattr(client_config, "R2_PUBLIC_BASE_URL", ""),
    }
    if os.path.exists(SETTINGS_JSON_PATH):
        try:
            with open(SETTINGS_JSON_PATH, "r", encoding="utf-8") as fh:
                overrides = json.load(fh)
            if isinstance(overrides, dict):
                defaults.update(overrides)
        except Exception:
            pass
    return defaults


def generate_share_token():
    """Return an unguessable 12-char token (~72-bit entropy) so cloud URLs stay compact Version 5 QR."""
    return secrets.token_urlsafe(9)


def compute_verify_code(lab_no, patient_name, test_name, report_date, status_text):
    """Short deterministic verification code embedded in offline QR summaries."""
    raw = f"{lab_no}|{patient_name}|{test_name}|{report_date}|{status_text}".encode("utf-8", errors="ignore")
    return hashlib.sha256(raw).hexdigest()[:8].upper()


_SHORT_TEST_LABELS = {
    "COMPLETE BLOOD COUNT (CBC)": "CBC",
    "CLINICAL CHEMISTRY": "Chemistry",
    "HORMONES PANEL": "Hormones",
    "TUMOR MARKERS": "Tumor",
    "MICROBIOLOGY & CULTURE": "Micro",
    "SEROLOGY — VIROLOGY": "Virology",
    "SEROLOGY — IMMUNOLOGY": "Immunology",
    "URINE ANALYSIS": "Urine",
    "SEMEN ANALYSIS": "Semen",
    "STOOL ANALYSIS": "Stool",
    "LABORATORY REPORT": "Lab Report",
}

_SHORT_STATUS_LABELS = {
    "Within Normal Limits": "Normal",
    "Some Values Out of Range": "Abnormal",
    "No Bacterial Growth": "No Growth",
    "Culture Growth Detected": "Growth",
    "Culture Report Recorded": "Recorded",
    "Verified Lab Report": "Verified",
}


def build_offline_qr_payload(lab_name, lab_no, patient_name, test_name, report_date, status_text, verify_code):
    """Compact plain-text summary (~60-76 bytes) for low-density, instant-scan Version 4 QR."""
    lab = str(lab_name or "Lab").strip()[:20]
    p_name = str(patient_name or "N/A").strip()[:22]
    raw_test = str(test_name or "Report").strip()
    short_test = _SHORT_TEST_LABELS.get(raw_test, raw_test)[:14]
    short_date = str(report_date or "").strip().split(" ")[0]
    raw_status = str(status_text or "Verified").strip()
    short_status = _SHORT_STATUS_LABELS.get(raw_status, raw_status)[:10]
    parts = [
        lab,
        str(lab_no or "N/A").strip(),
        p_name,
        f"{short_test}|{short_date}|{short_status}",
    ]
    if verify_code:
        parts.append(f"#{str(verify_code).strip()[:8]}")
    return "\n".join(parts)


def is_cloud_configured(settings=None):
    """True when a supported cloud provider has the credentials needed to upload PDFs."""
    s = settings if settings is not None else load_lab_settings()
    provider = str(s.get("cloud_provider", "none") or "none").strip().lower()
    if provider == "supabase":
        return bool(s.get("supabase_url") and s.get("supabase_key") and s.get("supabase_bucket"))
    if provider == "r2":
        if not (s.get("r2_endpoint_url") and s.get("r2_access_key_id") and s.get("r2_secret_access_key") and s.get("r2_bucket") and s.get("r2_public_base_url")):
            return False
        try:
            import boto3  # noqa: F401
            return True
        except ImportError:
            return False
    return False


def get_public_cloud_url(share_token, settings=None):
    """Return the exact HTTPS URL for a report PDF before uploading it (enables 1-pass QR)."""
    if not share_token:
        return None
    s = settings if settings is not None else load_lab_settings()
    if not is_cloud_configured(s):
        return None
    provider = str(s.get("cloud_provider", "none")).strip().lower()
    object_key = f"reports/{share_token}.pdf"
    if provider == "supabase":
        base = str(s["supabase_url"]).rstrip("/")
        bucket = str(s["supabase_bucket"]).strip("/")
        return f"{base}/storage/v1/object/public/{bucket}/{object_key}"
    if provider == "r2":
        base = str(s["r2_public_base_url"]).rstrip("/")
        return f"{base}/{object_key}"
    return None


def upload_pdf_to_cloud(pdf_path, share_token, settings=None, timeout=20):
    """Upload a generated PDF to the configured cloud bucket. Returns (ok, url_or_error)."""
    if not pdf_path or not os.path.exists(pdf_path) or not share_token:
        return False, "Missing PDF file or share token"
    s = settings if settings is not None else load_lab_settings()
    if not is_cloud_configured(s):
        return False, "Cloud storage not configured"

    provider = str(s.get("cloud_provider", "none")).strip().lower()
    object_key = f"reports/{share_token}.pdf"
    public_url = get_public_cloud_url(share_token, s)

    if provider == "supabase":
        base = str(s["supabase_url"]).rstrip("/")
        bucket = str(s["supabase_bucket"]).strip("/")
        key = str(s["supabase_key"]).strip()
        upload_url = f"{base}/storage/v1/object/{bucket}/{object_key}"
        try:
            with open(pdf_path, "rb") as fh:
                data = fh.read()
            headers = {
                "apikey": key,
                "Content-Type": "application/pdf",
                "x-upsert": "true",
            }
            if not key.startswith("sb_publishable_"):
                headers["Authorization"] = f"Bearer {key}"
            req = urllib.request.Request(
                upload_url,
                data=data,
                method="POST",
                headers=headers,
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if 200 <= resp.status < 300:
                    return True, public_url
                return False, f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            return False, f"HTTP {exc.code}: {exc.reason}"
        except Exception as exc:
            return False, str(exc)

    if provider == "r2":
        try:
            import boto3
            client = boto3.client(
                "s3",
                endpoint_url=s["r2_endpoint_url"],
                aws_access_key_id=s["r2_access_key_id"],
                aws_secret_access_key=s["r2_secret_access_key"],
                region_name="auto",
            )
            with open(pdf_path, "rb") as fh:
                client.put_object(
                    Bucket=s["r2_bucket"],
                    Key=object_key,
                    Body=fh.read(),
                    ContentType="application/pdf",
                )
            return True, public_url
        except Exception as exc:
            return False, str(exc)

    return False, f"Unsupported cloud provider: {provider}"
