"""
===============================================
PDF generation service - full infographic medical reports
===============================================
Every report type shares the cohesive modern diagnostics design:
- Wave header with lab logo, name, tagline & contact details
- Rounded patient info card with vector silhouette & calendar icons
- Dark navy rounded title banner & spaced uppercase subtitle
- Styled zebra results table with dynamic H / L / Positive / Sensitive flags
- Tailored right sidebar: "About ...", 3 illustrated info cards,
  and dynamic "What Your Report Shows?" summary + overall pill
- Tailored bottom-left illustrated educational strip (4–5 panels)
- Vector-crisp curved wave footer with ECG pulse lines & tagline
- Full Unicode + Arabic/Urdu text shaping via bundled Arial TTF
"""

import io
import json
import os
import re
import threading
from datetime import datetime

from arabic_reshaper import reshape
from bidi.algorithm import get_display
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

import env_config as client_config
from config import DATA_DIR, FONT_PATH, HEADER_IMAGE_PATH, PDF_OUTPUT_DIR, REPORT_ASSETS_DIR, STATIC_DIR
from models.database import getdb
from services.cloud_service import (
    build_offline_qr_payload,
    compute_verify_code,
    generate_share_token,
    get_public_cloud_url,
    is_cloud_configured,
    load_lab_settings,
    upload_pdf_to_cloud,
)

# =======================================
# Constants & Color Palette
# =======================================
SHOW_ALL_FIELDS = ['URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS']
STANDALONE_ANALYSES = ['URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS', 'MICROBIOLOGY', 'LAP_REPORT']

NAVY = colors.HexColor("#0B2E59")
BLUE = colors.HexColor("#16579C")
SKY = colors.HexColor("#2FA8E0")
ICE = colors.HexColor("#F1F7FD")
ZEBRA = colors.HexColor("#F4F8FC")
BORDER = colors.HexColor("#B7D3EB")
GRID = colors.HexColor("#D2E2F0")
TEXT_DARK = colors.HexColor("#0F172A")
TEXT_MID = colors.HexColor("#334155")
WHITE = colors.white

GREEN = colors.HexColor("#1F9D55")
GREEN_BG = colors.HexColor("#E8F7EE")
RED = colors.HexColor("#DC2626")
RED_BG = colors.HexColor("#FEF2F2")
AMBER = colors.HexColor("#D97706")

# Soft tint themes for the 3 sidebar cards
TINT_RED = (colors.HexColor("#FFF3F3"), colors.HexColor("#F2C4C4"), colors.HexColor("#991B1B"))
TINT_BLUE = (colors.HexColor("#EFF6FF"), colors.HexColor("#BAD6F5"), colors.HexColor("#1E40AF"))
TINT_PURPLE = (colors.HexColor("#F6F2FF"), colors.HexColor("#D3C1F5"), colors.HexColor("#5B21B6"))
TINT_TEAL = (colors.HexColor("#ECFEFF"), colors.HexColor("#A5E4EE"), colors.HexColor("#0E7490"))
TINT_AMBER = (colors.HexColor("#FFFBEB"), colors.HexColor("#F5D896"), colors.HexColor("#B45309"))
TINT_GREEN = (colors.HexColor("#ECFDF5"), colors.HexColor("#A7E8C9"), colors.HexColor("#047857"))

# Client branding (safe defaults if older client_config.py lacks optional keys)
LAB_NAME_EN = getattr(client_config, "LAB_NAME_EN", "Laboratory System")
LAB_SUBTITLE = getattr(client_config, "LAB_SUBTITLE", "Diagnostics & Labs")
LAB_TAGLINE = getattr(client_config, "LAB_TAGLINE", "Your Health, Our Priority")
LAB_FOOTER_TAGLINE = getattr(client_config, "LAB_FOOTER_TAGLINE", "Stay Healthy... Stay Happy...")
LAB_PHONE = getattr(client_config, "LAB_PHONE", "")
LAB_EMAIL = getattr(client_config, "LAB_EMAIL", "")
LAB_ADDRESS = getattr(client_config, "LAB_ADDRESS", "")
LAB_LICENSE_EN = getattr(client_config, "LAB_LICENSE_EN", "")

ANALYSIS_DISPLAY_NAMES = {
    'CLINICAL_CHEMISTRY': 'CLINICAL CHEMISTRY',
    'HEMATOLOGY': 'COMPLETE BLOOD COUNT (CBC)',
    'HORMONES': 'HORMONES PANEL',
    'TUMOR_MARKERS': 'TUMOR MARKERS',
    'MICROBIOLOGY': 'MICROBIOLOGY & CULTURE',
    'SERO_VIROLOGY': 'SEROLOGY — VIROLOGY',
    'SERO_IMMU': 'SEROLOGY — IMMUNOLOGY',
    'URINE_ANALYSIS': 'URINE ANALYSIS',
    'SEMEN_ANALYSIS': 'SEMEN ANALYSIS',
    'STOOL_ANALYSIS': 'STOOL ANALYSIS',
    'LAP_REPORT': 'LABORATORY REPORT',
}

ANALYSIS_SUBTITLES = {
    'CLINICAL_CHEMISTRY': 'BIOCHEMISTRY REPORT',
    'HEMATOLOGY': 'HEMATOLOGY REPORT',
    'HORMONES': 'ENDOCRINOLOGY REPORT',
    'TUMOR_MARKERS': 'ONCOLOGY MARKERS REPORT',
    'MICROBIOLOGY': 'CULTURE & SENSITIVITY REPORT',
    'SERO_VIROLOGY': 'VIROLOGY REPORT',
    'SERO_IMMU': 'IMMUNOLOGY REPORT',
    'URINE_ANALYSIS': 'ROUTINE URINALYSIS REPORT',
    'SEMEN_ANALYSIS': 'ANDROLOGY REPORT',
    'STOOL_ANALYSIS': 'STOOL EXAMINATION REPORT',
    'LAP_REPORT': 'CLINICAL REPORT',
}

SAMPLE_TYPES = {
    'HEMATOLOGY': 'Whole Blood (EDTA)',
    'CLINICAL_CHEMISTRY': 'Serum',
    'HORMONES': 'Serum',
    'TUMOR_MARKERS': 'Serum',
    'SERO_IMMU': 'Serum',
    'SERO_VIROLOGY': 'Serum',
    'URINE_ANALYSIS': 'Urine',
    'SEMEN_ANALYSIS': 'Semen',
    'STOOL_ANALYSIS': 'Stool',
    'MICROBIOLOGY': 'Clinical Specimen',
    'LAP_REPORT': 'Clinical Report',
    'GENERAL': 'Clinical Sample',
}

LAB_NO_PREFIX = {
    'HEMATOLOGY': 'CBC',
    'CLINICAL_CHEMISTRY': 'BIO',
    'HORMONES': 'HRM',
    'TUMOR_MARKERS': 'TMR',
    'SERO_IMMU': 'IMM',
    'SERO_VIROLOGY': 'VIR',
    'URINE_ANALYSIS': 'URN',
    'SEMEN_ANALYSIS': 'SMN',
    'STOOL_ANALYSIS': 'STL',
    'MICROBIOLOGY': 'MIC',
    'LAP_REPORT': 'LAB',
    'GENERAL': 'GEN',
}

CBC_TEMPLATE_ROWS = [
    ("hb",          "Hemoglobin (Hb)",             "g/dL",       "13.0 – 17.0", False),
    ("rbc",         "RBC Count",                   "million/µL", "4.5 – 5.9",   False),
    ("hct",         "Hematocrit (Hct)",            "%",          "40 – 52",     False),
    ("mcv",         "MCV",                         "fL",         "80 – 100",    False),
    ("mch",         "MCH",                         "pg",         "27 – 33",     False),
    ("mchc",        "MCHC",                        "g/dL",       "32 – 36",     False),
    ("rdw_cv",      "RDW-CV",                      "%",          "11.5 – 14.5", False),
    ("wbc",         "Total Leucocyte Count (WBC)", "×10³/µL",    "4.0 – 11.0",  False),
    ("neutrophils", "Neutrophils",                 "%",          "40 – 75",     True),
    ("lymphocytes", "Lymphocytes",                 "%",          "20 – 45",     True),
    ("monocytes",   "Monocytes",                   "%",          "2 – 10",      True),
    ("eosinophils", "Eosinophils",                 "%",          "1 – 6",       True),
    ("basophils",   "Basophils",                   "%",          "0 – 1",       True),
    ("platelets",   "Platelet Count",              "lakhs/µL",   "1.5 – 4.5",   False),
    ("mpv",         "MPV",                         "fL",         "7.5 – 11.5",  False),
]

CBC_KEY_ALIASES = {
    "hemoglobin": "hb", "hemoglobin_hb": "hb", "rbc_count": "rbc",
    "hematocrit": "hct", "pcv": "hct", "rdw": "rdw_cv", "tlc": "wbc",
    "platelet_count": "platelets",
}

_ACRONYM_LABELS = {
    "hba1c": "HbA1c", "hdl": "HDL Cholesterol", "ldl": "LDL Cholesterol",
    "ast_agot": "AST (SGOT)", "alt_agpt": "ALT (SGPT)", "ldh": "LDH",
    "cpk": "CPK", "tsh": "TSH", "fsh": "FSH", "lh": "LH",
    "total_t4": "Total T4", "total_t3": "Total T3", "free_t4": "Free T4",
    "free_t3": "Free T3", "beta_hcg": "Beta-hCG", "cea": "CEA", "psa": "PSA",
    "ca_15_3": "CA 15-3", "ca_125": "CA-125", "ca_19_9": "CA 19-9",
    "rf": "RF", "crp": "CRP", "asot": "ASOT", "vdrl": "VDRL",
    "hbsag": "HBsAg", "hbeag": "HBeAg", "hbcigm": "HBc IgM",
    "hbcab_total": "HBcAb Total", "hbeab": "HBeAb", "hbsab": "HBsAb",
    "hav_igm": "HAV IgM", "hcv": "HCV", "hiv_1_and_2": "HIV 1 & 2",
    "ebv_igm": "EBV IgM", "ebv_igg": "EBV IgG", "cmv_igm": "CMV IgM",
    "cmv_igg": "CMV IgG", "ph": "pH", "wbc_hpf": "WBC / HPF",
    "rbc_hpf": "RBC / HPF", "casts_lpf": "Casts / LPF",
    "epithelial_cells_hpf": "Epith. Cells / HPF",
    "spermatocyte_hpf": "Spermatocytes / HPF",
}

# =======================================
# Tailored Infographic Profiles for EVERY Report Type
# =======================================
REPORT_INFOGRAPHICS = {
    "HEMATOLOGY": {
        "about_title": "About CBC",
        "about_text": "A Complete Blood Count (CBC) is a simple blood test that checks the levels and health of your red blood cells, white blood cells and platelets.",
        "cards": [
            ("rbc_img.png", "Red Blood Cells (RBC)", ["Carry oxygen in your blood.", "Normal Hb: 13–17 g/dL"], TINT_RED),
            ("wbc_img.png", "White Blood Cells (WBC)", ["Fight infection and boost immunity.", "Normal: 4–11 ×10³/µL"], TINT_BLUE),
            ("platelets_img.png", "Platelets", ["Help in blood clotting.", "Normal: 1.5–4.5 lakhs/µL"], TINT_PURPLE),
        ],
        "strip_title": "TLC & Its Components",
        "strip_intro": "TLC stands for Total Leucocyte Count, which is the total number of white blood cells in your blood. It includes:",
        "strip_items": [
            ("tlc_neutrophils.png", "Neutrophils", "(40–75%)"),
            ("tlc_lymphocytes.png", "Lymphocytes", "(20–45%)"),
            ("tlc_monocytes.png", "Monocytes", "(2–10%)"),
            ("tlc_eosinophils.png", "Eosinophils", "(1–6%)"),
            ("tlc_basophils.png", "Basophils", "(0–1%)"),
        ],
    },
    "CLINICAL_CHEMISTRY": {
        "about_title": "About Biochemistry",
        "about_text": "Clinical chemistry evaluates blood sugar, kidney function, liver enzymes, proteins and lipid balance to assess overall metabolic and organ health.",
        "cards": [
            ("chem_glucose.png", "Blood Glucose", ["Primary energy source for cells.", "HbA1c < 7.0%: good control."], TINT_RED),
            ("chem_kidney.png", "Kidney Function", ["Filters waste and balances fluids.", "Checks Urea, Creatinine & Acid."], TINT_BLUE),
            ("chem_liver.png", "Liver & Enzymes", ["Supports metabolism & detox.", "Checks Bilirubin, AST & ALT."], TINT_AMBER),
        ],
        "strip_title": "Key Biochemistry Systems",
        "strip_intro": "These blood chemistry markers work together to give a clear picture of your body's vital metabolic functions:",
        "strip_items": [
            ("chem_glucose.png", "Glucose & HbA1c", "Sugar Control"),
            ("chem_kidney.png", "Renal Profile", "Kidney Filtration"),
            ("chem_liver.png", "Liver Enzymes", "Metabolic Health"),
            ("general_chart.png", "Lipid Panel", "Heart & Vessels"),
        ],
    },
    "HORMONES": {
        "about_title": "About Hormones",
        "about_text": "Hormones act as chemical messengers controlling metabolism, growth, energy, mood and reproductive balance throughout the body.",
        "cards": [
            ("hormone_thyroid.png", "Thyroid Panel", ["Regulates energy & metabolism.", "Includes TSH, T3 & T4 levels."], TINT_PURPLE),
            ("hormone_balance.png", "Endocrine Balance", ["Coordinates organ signaling.", "Small shifts affect well-being."], TINT_TEAL),
            ("general_vials.png", "Testing Timing", ["Levels vary by time & cycle.", "Compare with doctor's guidance."], TINT_BLUE),
        ],
        "strip_title": "Key Hormone Systems",
        "strip_intro": "Hormone panels help diagnose thyroid, fertility and endocrine conditions across these major pathways:",
        "strip_items": [
            ("hormone_thyroid.png", "Thyroid Axis", "TSH, T3 & T4"),
            ("hormone_balance.png", "Reproductive", "FSH, LH & HCG"),
            ("general_vials.png", "Sample Timing", "Morning / Cycle"),
            ("general_shield.png", "Clinical Review", "Endocrine Care"),
        ],
    },
    "TUMOR_MARKERS": {
        "about_title": "About Tumor Markers",
        "about_text": "Tumor markers are proteins or biological substances measured in blood to assist physicians in screening, diagnosis follow-up and therapy monitoring.",
        "cards": [
            ("tumor_dna.png", "Biomarkers", ["Cellular proteins or antigens.", "Interpreted with clinical context."], TINT_PURPLE),
            ("general_chart.png", "Trend Tracking", ["Comparing serial values matters.", "Single mild elevations vary."], TINT_BLUE),
            ("general_shield.png", "Medical Context", ["Not standalone cancer diagnoses.", "Always consult your physician."], TINT_GREEN),
        ],
        "strip_title": "Understanding Tumor Markers",
        "strip_intro": "Clinicians interpret marker results alongside patient history, imaging and repeat trend testing:",
        "strip_items": [
            ("tumor_dna.png", "Protein Markers", "PSA, CEA, CA"),
            ("general_vials.png", "Blood Sample", "Serum Assay"),
            ("general_chart.png", "Serial Trends", "Follow-Up Value"),
            ("general_shield.png", "Specialist Review", "Clinical Action"),
        ],
    },
    "SERO_IMMU": {
        "about_title": "About Immunology",
        "about_text": "Serology and immunology tests detect antibodies and inflammatory markers to evaluate immune response, autoimmune conditions and infections.",
        "cards": [
            ("immu_antibody.png", "Antibodies (Ig)", ["Immune proteins targeting antigens.", "Indicate active or past exposure."], TINT_BLUE),
            ("wbc_img.png", "Inflammation", ["CRP, RF & ASOT rise with flare.", "Tracks acute or chronic activity."], TINT_TEAL),
            ("general_shield.png", "Interpretation", ["Negative means not detected.", "Positive needs clinical review."], TINT_GREEN),
        ],
        "strip_title": "Key Immune Indicators",
        "strip_intro": "Immunology tests support rapid assessment of inflammatory states and antibody-mediated immunity:",
        "strip_items": [
            ("immu_antibody.png", "Antibody Response", "Specific Immunity"),
            ("wbc_img.png", "Inflammatory", "CRP, RF & ASOT"),
            ("virus_icon.png", "Infection Screen", "Widal / Brucella"),
            ("general_shield.png", "Result Guide", "Doctor Advice"),
        ],
    },
    "SERO_VIROLOGY": {
        "about_title": "About Virology",
        "about_text": "Virology blood tests detect specific viral antigens or antibodies (IgM / IgG) to screen for current infection, recovery or vaccine immunity.",
        "cards": [
            ("virus_icon.png", "Viral Antigens", ["Surface proteins of a virus.", "Show active viral presence."], TINT_RED),
            ("immu_antibody.png", "IgM vs IgG", ["IgM rises early in infection.", "IgG shows past exposure/immunity."], TINT_BLUE),
            ("general_vials.png", "Window Period", ["Early tests may be negative.", "Repeat if clinically advised."], TINT_PURPLE),
        ],
        "strip_title": "Key Virology Concepts",
        "strip_intro": "Understanding antigen and antibody timing helps explain hepatitis, TORCH and viral screening results:",
        "strip_items": [
            ("virus_icon.png", "Antigen (Ag)", "Current Infection"),
            ("immu_antibody.png", "IgM Antibody", "Recent Exposure"),
            ("general_shield.png", "IgG Antibody", "Long-Term Immunity"),
            ("general_chart.png", "Follow-Up", "Repeat if Needed"),
        ],
    },
    "URINE_ANALYSIS": {
        "about_title": "About Urinalysis",
        "about_text": "A routine urine test examines physical appearance, chemical markers and microscopic elements to check kidney health, hydration and urinary infections.",
        "cards": [
            ("urine_sample.png", "Physical Exam", ["Checks color, clarity & gravity.", "Reflects hydration & diet."], TINT_AMBER),
            ("chem_kidney.png", "Chemical Screen", ["Tests pH, protein & glucose.", "Detects early kidney stress."], TINT_BLUE),
            ("wbc_img.png", "Microscopy", ["Counts WBC, RBC & crystals.", "Helps identify UTI or stones."], TINT_TEAL),
        ],
        "strip_title": "Urinalysis Components",
        "strip_intro": "Routine urinalysis combines three complementary steps to evaluate urinary tract and kidney health:",
        "strip_items": [
            ("urine_sample.png", "Physical Check", "Color & Clarity"),
            ("general_chart.png", "Dipstick Test", "pH, Sugar, Protein"),
            ("wbc_img.png", "Microscopic", "Cells & Crystals"),
            ("chem_kidney.png", "Renal Wellness", "Hydration & Care"),
        ],
    },
    "SEMEN_ANALYSIS": {
        "about_title": "About Semen Test",
        "about_text": "Semen analysis evaluates sample volume, sperm concentration, movement (motility) and shape (morphology) to assess male reproductive health.",
        "cards": [
            ("semen_cell.png", "Count & Volume", ["Assesses concentration & fluid.", "Reflects duct & gland health."], TINT_BLUE),
            ("general_chart.png", "Motility Grades", ["Grades A–D measure movement.", "Key factor for natural fertility."], TINT_TEAL),
            ("wbc_img.png", "Morphology & WBC", ["Checks normal cell shape.", "High WBC may suggest infection."], TINT_PURPLE),
        ],
        "strip_title": "Key Fertility Parameters",
        "strip_intro": "Standard semen evaluation reviews four primary metrics recommended for male fertility assessment:",
        "strip_items": [
            ("general_vials.png", "Physical Props", "Volume & pH"),
            ("semen_cell.png", "Sperm Count", "mill / mL"),
            ("general_chart.png", "Motility (A–D)", "Progressive Move"),
            ("general_shield.png", "Morphology", "Normal Structure"),
        ],
    },
    "STOOL_ANALYSIS": {
        "about_title": "About Stool Test",
        "about_text": "Stool examination evaluates color, consistency, digestive residues, inflammatory cells and parasites to help diagnose gastrointestinal issues.",
        "cards": [
            ("stool_gut.png", "Macroscopic", ["Color, consistency & mucous.", "Shows digestion & gut status."], TINT_TEAL),
            ("wbc_img.png", "Microscopic Cells", ["Checks RBCs and WBCs.", "Screens gut inflammation."], TINT_BLUE),
            ("micro_petri.png", "Parasite Screen", ["Looks for ova & protozoa.", "Guides targeted GI treatment."], TINT_GREEN),
        ],
        "strip_title": "Stool Examination Steps",
        "strip_intro": "Routine stool testing checks both visible and microscopic clues to evaluate digestive tract wellness:",
        "strip_items": [
            ("stool_gut.png", "Physical Check", "Color & Texture"),
            ("wbc_img.png", "WBC / RBC", "Inflammation"),
            ("micro_petri.png", "Ova & Parasites", "Microscopy"),
            ("general_shield.png", "GI Wellness", "Clinical Guidance"),
        ],
    },
    "MICROBIOLOGY": {
        "about_title": "About Culture Test",
        "about_text": "Microbiology culture grows bacteria from clinical specimens to identify the organism causing infection and find the most effective antibiotic.",
        "cards": [
            ("micro_petri.png", "Organism Growth", ["Identifies bacterial pathogen.", "Evaluates colony count & stain."], TINT_GREEN),
            ("micro_antibiotic.png", "Antibiotic Panel", ["Tests drug effectiveness in lab.", "Reduces unnecessary antibiotic use."], TINT_BLUE),
            ("general_shield.png", "Sensitivity Key", ["Sensitive: likely effective.", "Resistant: unlikely to work."], TINT_TEAL),
        ],
        "strip_title": "Antibiotic Sensitivity Guide",
        "strip_intro": "Sensitivity results help your physician select targeted, effective therapy for faster recovery:",
        "strip_items": [
            ("micro_petri.png", "Culture Plate", "Pathogen Growth"),
            ("general_shield.png", "Sensitive (S)", "Recommended Drug"),
            ("micro_antibiotic.png", "Intermediate (I)", "Dose Dependent"),
            ("virus_icon.png", "Resistant (R)", "Avoid This Drug"),
        ],
    },
    "GENERAL": {
        "about_title": "About This Report",
        "about_text": "This diagnostic laboratory report summarizes your measured parameters alongside reference ranges to support accurate clinical evaluation.",
        "cards": [
            ("general_vials.png", "Sample & Method", ["Processed under lab QC standards.", "Verified before final reporting."], TINT_BLUE),
            ("general_chart.png", "Reference Ranges", ["Compare results against range.", "Age & gender can affect normals."], TINT_TEAL),
            ("general_shield.png", "Clinical Guidance", ["Share results with your doctor.", "Mild shifts may be temporary."], TINT_GREEN),
        ],
        "strip_title": "Understanding Your Results",
        "strip_intro": "Review each parameter with its unit and reference range below, and follow up with your physician if flagged:",
        "strip_items": [
            ("general_vials.png", "Sample Check", "Quality Controlled"),
            ("general_chart.png", "Range Match", "Normal vs H / L"),
            ("immu_antibody.png", "Health Insight", "Clinical Context"),
            ("general_shield.png", "Doctor Review", "Next Steps"),
        ],
    },
    "LAP_REPORT": {
        "about_title": "About This Report",
        "about_text": "A specialist narrative laboratory report presenting detailed observations, diagnostic impressions and physician-oriented clinical findings.",
        "cards": [
            ("general_chart.png", "Detailed Review", ["Structured clinical narrative.", "Prepared from lab findings."], TINT_BLUE),
            ("general_vials.png", "Quality Check", ["Specimen verified and documented.", "Standard lab protocol followed."], TINT_TEAL),
            ("general_shield.png", "Next Steps", ["Discuss findings with your doctor.", "Keep for medical records."], TINT_GREEN),
        ],
        "strip_title": "Report Care & Guidance",
        "strip_intro": "Keep this report for follow-up visits and review all conclusions with your referring healthcare provider:",
        "strip_items": [
            ("general_vials.png", "Specimen", "Verified Sample"),
            ("general_chart.png", "Evaluation", "Expert Analysis"),
            ("immu_antibody.png", "Findings", "Documented Notes"),
            ("general_shield.png", "Follow-Up", "Physician Advice"),
        ],
    },
}

_FONTS = {
    "regular": "Helvetica",
    "bold": "Helvetica-Bold",
    "italic": "Helvetica-Oblique",
    "bold_italic": "Helvetica-BoldOblique",
    "arabic_ok": False,
}


# =======================================
# Font, Asset & Text Helpers
# =======================================

_IMAGE_CACHE = {}
_IMAGE_LOCK = threading.Lock()
_FONT_LOCK = threading.Lock()
_PDF_LOCKS = {}
_PDF_LOCKS_GUARD = threading.Lock()


def get_pdf_lock(key):
    """Per-file lock so background generation and on-demand Print never collide."""
    with _PDF_LOCKS_GUARD:
        lock = _PDF_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _PDF_LOCKS[key] = lock
        return lock


def _asset(name):
    """Resolve asset path, automatically preferring optimized .jpg when present."""
    stem, ext = os.path.splitext(name)
    if ext.lower() == ".png":
        jpg_path = os.path.join(REPORT_ASSETS_DIR, f"{stem}.jpg")
        if os.path.exists(jpg_path):
            return jpg_path
    return os.path.join(REPORT_ASSETS_DIR, name)


def _get_image_reader(path):
    """Return a thread-safe (ImageReader, is_opaque) backed by mtime-keyed in-memory bytes."""
    if not path or not os.path.exists(path):
        return None, True
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None, True
    with _IMAGE_LOCK:
        cached = _IMAGE_CACHE.get(path)
        if cached is not None and cached[0] == mtime:
            raw_bytes, is_opaque = cached[1], cached[2]
        else:
            with open(path, "rb") as fh:
                raw_bytes = fh.read()
            is_opaque = path.lower().endswith((".jpg", ".jpeg"))
            _IMAGE_CACHE[path] = (mtime, raw_bytes, is_opaque)
    return ImageReader(io.BytesIO(raw_bytes)), is_opaque


def _find_optional_data_image(configured_path, stem_name):
    """Resolve optional user image (e.g., signature/stamp) from settings or LapData/."""
    if configured_path and os.path.exists(configured_path):
        return configured_path
    for ext in (".png", ".jpg", ".jpeg"):
        candidate = os.path.join(DATA_DIR, f"{stem_name}{ext}")
        if os.path.exists(candidate):
            return candidate
    return None


def _quick_report_status(analysis_type, results):
    """Return concise status text for offline QR verification summary."""
    atype = str(analysis_type or "").upper()
    if atype == "MICROBIOLOGY":
        for r in results:
            kn = re.sub(r"[\s/()-]+", "_", str(r[0] or "").lower()).strip("_")
            if kn == "organism" and r[1]:
                txt = str(r[1]).strip().lower()
                return "No Bacterial Growth" if "negative" in txt else "Culture Growth Detected"
        return "Culture Report Recorded"
    statuses = []
    for r in results:
        val = str(r[1] or "").strip()
        rng = r[3] if len(r) > 3 and r[3] else ""
        if val and rng:
            st = _eval_range_status(val, rng)
            if st:
                statuses.append(st)
    if statuses:
        if any(s in ("high", "low", "alert") for s in statuses):
            return "Some Values Out of Range"
        return "Within Normal Limits"
    return "Verified Lab Report"


def _draw_qr_code(c, payload, x, y, size=54):
    """Draw a razor-sharp, high-contrast vector QR code with guaranteed 4-module white quiet zone."""
    if not payload:
        return False
    text = str(payload)
    matrix = None
    try:
        import qrcode
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=1,
            border=0,
        )
        qr.add_data(text)
        qr.make(fit=True)
        matrix = qr.get_matrix()
    except Exception:
        matrix = None

    if matrix:
        n = len(matrix)
        border = 4  # Standard ISO/IEC 18004 4-module white quiet zone
        total = n + 2 * border
        mod = size / float(total)
        # Pure white background with NO dark border touching modules
        c.saveState()
        c.setFillColor(WHITE)
        c.rect(x, y, size, size, stroke=0, fill=1)
        c.setFillColor(colors.black)
        # Merge adjacent horizontal dark modules into single crisp vector rects
        for r_idx, row in enumerate(matrix):
            ry = y + (total - 1 - (r_idx + border)) * mod
            c_idx = 0
            while c_idx < n:
                if row[c_idx]:
                    start = c_idx
                    while c_idx < n and row[c_idx]:
                        c_idx += 1
                    rx = x + (start + border) * mod
                    rw = (c_idx - start) * mod
                    c.rect(rx, ry, rw + 0.03, mod + 0.03, stroke=0, fill=1)
                else:
                    c_idx += 1
        c.restoreState()
        return True

    # Fallback: ReportLab built-in QrCodeWidget (pure white box, 4-module quiet zone)
    try:
        c.saveState()
        c.setFillColor(WHITE)
        c.rect(x, y, size, size, stroke=0, fill=1)
        c.restoreState()
        qr_widget = QrCodeWidget(text, barLevel="L", barBorder=4)
        bounds = qr_widget.getBounds()
        bw = bounds[2] - bounds[0]
        bh = bounds[3] - bounds[1]
        if bw <= 0 or bh <= 0:
            return False
        d = Drawing(size, size, transform=[size / bw, 0, 0, size / bh, -bounds[0] * size / bw, -bounds[1] * size / bh])
        d.add(qr_widget)
        renderPDF.draw(d, c, x, y)
        return True
    except Exception:
        return False


def _draw_rounded_image(c, name, x, y, w, h, radius=6.0):
    """Draw a fast JPEG (or cached PNG) clipped cleanly to a rounded rectangle."""
    reader, is_opaque = _get_image_reader(_asset(name))
    if not reader:
        return False
    iw, ih = reader.getSize()
    if iw <= 0 or ih <= 0:
        return False
    scale = min(w / float(iw), h / float(ih))
    dw, dh = iw * scale, ih * scale
    dx, dy = x + (w - dw) / 2.0, y + (h - dh) / 2.0
    c.saveState()
    clip = c.beginPath()
    clip.roundRect(dx, dy, dw, dh, min(radius, dw * 0.16, dh * 0.16))
    c.clipPath(clip, stroke=0, fill=0)
    c.drawImage(reader, dx, dy, width=dw, height=dh, mask=None if is_opaque else "auto")
    c.restoreState()
    return True


def setup_fonts():
    """Register bundled Arial TTF family (thread-safe, once per process)."""
    with _FONT_LOCK:
        if _FONTS["arabic_ok"]:
            return True
        fonts_dir = os.path.join(STATIC_DIR, "fonts")
        candidates = [
            ("regular", "arial.ttf", "Arial.ttf"),
            ("bold", "arialbd.ttf", "arialbd.ttf"),
            ("italic", "ariali.ttf", "ariali.ttf"),
            ("bold_italic", "arialbi.ttf", "arialbi.ttf"),
        ]
        registered = {}
        for role, lower_fn, alt_fn in candidates:
            path = os.path.join(fonts_dir, lower_fn)
            if not os.path.exists(path):
                path = os.path.join(fonts_dir, alt_fn)
            if not os.path.exists(path) and role == "regular":
                path = FONT_PATH
            if os.path.exists(path):
                font_name = f"Lab_{role}"
                try:
                    if font_name not in pdfmetrics.getRegisteredFontNames():
                        pdfmetrics.registerFont(TTFont(font_name, path))
                    registered[role] = font_name
                except Exception:
                    pass

        if "regular" in registered:
            _FONTS["regular"] = registered["regular"]
            _FONTS["bold"] = registered.get("bold", registered["regular"])
            _FONTS["italic"] = registered.get("italic", registered["regular"])
            _FONTS["bold_italic"] = registered.get("bold_italic", _FONTS["bold"])
            _FONTS["arabic_ok"] = True
            if "Arabic" not in pdfmetrics.getRegisteredFontNames():
                try:
                    ttf = os.path.join(fonts_dir, "arial.ttf")
                    pdfmetrics.registerFont(TTFont("Arabic", ttf if os.path.exists(ttf) else FONT_PATH))
                except Exception:
                    pass
        return _FONTS["arabic_ok"]


def _has_rtl(text):
    return bool(re.search(r'[\u0590-\u08FF\uFB50-\uFEFF]', str(text or "")))


def ar(text):
    if not text:
        return ""
    s = str(text)
    return get_display(reshape(s)) if _has_rtl(s) else s


def _fmt_text(text):
    return ar(text) if _FONTS["arabic_ok"] else str(text or "")


def _normalize_display_label(raw_name):
    if not raw_name:
        return ""
    key = re.sub(r"[\s/()-]+", "_", str(raw_name).lower()).strip("_")
    if key in _ACRONYM_LABELS:
        return _ACRONYM_LABELS[key]
    return str(raw_name).replace("_", " ").title()


def _safe_date_display(raw_date, include_time=False):
    if not raw_date:
        return "—"
    s = str(raw_date).strip()
    for fmt in ("%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, fmt)
            if include_time and ("%I" in fmt or "%H" in fmt):
                return dt.strftime("%d-%m-%Y  %I:%M %p")
            return dt.strftime("%d-%m-%Y")
        except ValueError:
            continue
    return s


def _make_lab_no(analysis_type, sample_date, analysis_id):
    prefix = LAB_NO_PREFIX.get(analysis_type, "LAB")
    date_part = datetime.now().strftime("%y%m%d")
    if sample_date:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(sample_date))
        if m:
            date_part = f"{m.group(1)[2:]}{m.group(2)}{m.group(3)}"
    if analysis_id is None:
        return f"{prefix}-{date_part}-COMP"
    return f"{prefix}-{date_part}-{int(analysis_id):04d}"


def _fit_font_size(text, font_name, font_size, max_width, min_size=6.0):
    s = str(text or "")
    size = font_size
    while size > min_size:
        try:
            w = stringWidth(s, font_name, size)
        except Exception:
            w = len(s) * size * 0.55
        if w <= max_width:
            break
        size -= 0.4
    return size


def _draw_fitted_string(c, text, x, y, max_width, font_name=None, font_size=10, align="left", color=TEXT_DARK):
    fname = font_name or _FONTS["regular"]
    s = _fmt_text(text)
    size = _fit_font_size(s, fname, font_size, max_width)
    c.setFillColor(color)
    c.setFont(fname, size)
    if align == "center":
        c.drawCentredString(x, y, s)
    elif align == "right":
        c.drawRightString(x, y, s)
    else:
        c.drawString(x, y, s)


def _wrap_text(text, font_name, font_size, max_width):
    lines = []
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    for para in text.split("\n"):
        if not para.strip():
            lines.append("")
            continue
        cur_line = ""
        for word in para.split(" "):
            trial = f"{cur_line} {word}".strip() if cur_line else word
            try:
                w = stringWidth(trial, font_name, font_size)
            except Exception:
                w = len(trial) * font_size * 0.55
            if w <= max_width:
                cur_line = trial
            else:
                if cur_line:
                    lines.append(cur_line)
                cur_line = word
        if cur_line:
            lines.append(cur_line)
    return lines


def _eval_range_status(value_str, range_str):
    """Evaluate 'normal', 'low', 'high', or None for numeric & qualitative values."""
    val_raw = str(value_str or "").strip()
    rng_raw = str(range_str or "").strip()
    if not val_raw:
        return None
    vl = val_raw.lower()
    rl = rng_raw.lower()
    # Qualitative positive/negative matching
    if "negative" in rl or "absent" in rl or "nil" in rl:
        if any(w in vl for w in ("neg", "absent", "nil", "non-reactive", "normal", "not seen")):
            return "normal"
        if any(w in vl for w in ("pos", "present", "reactive", "+", "trace")):
            return "high"
    if not rng_raw:
        return None
    vm = re.search(r"[-+]?\d*\.?\d+", val_raw.replace(",", ""))
    if not vm:
        return None
    val = float(vm.group(0))
    rng = rng_raw.replace("–", "-").replace("—", "-").replace(",", "").strip()
    m_band = re.search(r"([-+]?\d*\.?\d+)\s*(?:-|to)\s*([-+]?\d*\.?\d+)", rng, re.I)
    if m_band:
        lo, hi = float(m_band.group(1)), float(m_band.group(2))
        if val < lo:
            return "low"
        if val > hi:
            return "high"
        return "normal"
    m_lt = re.search(r"<\s*=?\s*([-+]?\d*\.?\d+)", rng)
    if m_lt:
        return "high" if val > float(m_lt.group(1)) else "normal"
    m_gt = re.search(r">\s*=?\s*([-+]?\d*\.?\d+)", rng)
    if m_gt:
        return "low" if val < float(m_gt.group(1)) else "normal"
    return None


def _resolve_profile(analysis_type, custom_name=""):
    """Pick the best matching infographic profile (smart keyword detection for GENERAL)."""
    if analysis_type in REPORT_INFOGRAPHICS and analysis_type != "GENERAL":
        return REPORT_INFOGRAPHICS[analysis_type]
    hay = f"{custom_name or ''}".lower()
    keyword_map = [
        (["cbc", "blood count", "hematology", "hemoglobin", "wbc", "platelet"], "HEMATOLOGY"),
        (["liver", "lft", "kidney", "rft", "renal", "lipid", "cholesterol", "glucose", "sugar", "hba1c", "biochem", "chem"], "CLINICAL_CHEMISTRY"),
        (["thyroid", "hormone", "tsh", "t3", "t4", "fertility", "endocrine"], "HORMONES"),
        (["urine", "urinalysis"], "URINE_ANALYSIS"),
        (["stool", "fecal"], "STOOL_ANALYSIS"),
        (["semen", "sperm"], "SEMEN_ANALYSIS"),
        (["culture", "micro", "antibiotic", "sensitivity"], "MICROBIOLOGY"),
        (["tumor", "cancer", "psa", "cea", "ca-125", "ca 19"], "TUMOR_MARKERS"),
        (["viral", "virus", "hepatitis", "hiv", "torch", "hbv", "hcv"], "SERO_VIROLOGY"),
        (["sero", "immun", "crp", "widal", "antibody"], "SERO_IMMU"),
    ]
    for kws, key in keyword_map:
        if any(kw in hay for kw in kws):
            return REPORT_INFOGRAPHICS[key]
    return REPORT_INFOGRAPHICS["GENERAL"]


# =======================================
# Vector Icons
# =======================================

def _draw_pin_icon(c, cx, cy, color=BLUE):
    c.saveState()
    c.setFillColor(color)
    c.circle(cx, cy + 2.2, 3.0, stroke=0, fill=1)
    p = c.beginPath()
    p.moveTo(cx - 2.6, cy + 1.0)
    p.lineTo(cx, cy - 3.6)
    p.lineTo(cx + 2.6, cy + 1.0)
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    c.setFillColor(WHITE)
    c.circle(cx, cy + 2.2, 1.2, stroke=0, fill=1)
    c.restoreState()


def _draw_phone_icon(c, cx, cy, color=BLUE):
    c.saveState()
    c.setFillColor(color)
    c.roundRect(cx - 3.0, cy - 3.8, 6.0, 7.6, 1.2, stroke=0, fill=1)
    c.setFillColor(WHITE)
    c.rect(cx - 2.0, cy - 1.6, 4.0, 4.2, stroke=0, fill=1)
    c.circle(cx, cy - 2.6, 0.55, stroke=0, fill=1)
    c.restoreState()


def _draw_mail_icon(c, cx, cy, color=BLUE):
    c.saveState()
    c.setFillColor(color)
    c.roundRect(cx - 3.8, cy - 2.6, 7.6, 5.2, 0.8, stroke=0, fill=1)
    c.setStrokeColor(WHITE)
    c.setLineWidth(0.9)
    p = c.beginPath()
    p.moveTo(cx - 3.2, cy + 2.0)
    p.lineTo(cx, cy - 0.5)
    p.lineTo(cx + 3.2, cy + 2.0)
    c.drawPath(p, stroke=1, fill=0)
    c.restoreState()


def _draw_patient_avatar(c, cx, cy):
    c.saveState()
    c.setFillColor(NAVY)
    c.circle(cx, cy + 9, 8.5, stroke=0, fill=1)
    c.roundRect(cx - 15, cy - 15, 30, 17, 7, stroke=0, fill=1)
    c.restoreState()


def _draw_calendar_icon(c, x, y, size=26):
    c.saveState()
    c.setStrokeColor(BLUE)
    c.setLineWidth(1.6)
    c.setFillColor(WHITE)
    c.roundRect(x, y, size, size - 3, 3.5, stroke=1, fill=1)
    c.setFillColor(BLUE)
    c.roundRect(x, y + size - 9, size, 6, 2, stroke=0, fill=1)
    c.rect(x, y + size - 9, size, 3.5, stroke=0, fill=1)
    c.setFillColor(NAVY)
    c.roundRect(x + 5, y + size - 5, 3.2, 6, 1.2, stroke=0, fill=1)
    c.roundRect(x + size - 8.2, y + size - 5, 3.2, 6, 1.2, stroke=0, fill=1)
    c.setFillColor(BLUE)
    for r in range(2):
        for col in range(3):
            c.rect(x + 4.5 + col * 6.2, y + 3.8 + r * 5.2, 4.0, 3.4, stroke=0, fill=1)
    c.restoreState()


def _draw_status_circle(c, cx, cy, radius=4.8, status="normal"):
    c.saveState()
    if status == "normal":
        c.setFillColor(GREEN)
        c.circle(cx, cy, radius, stroke=0, fill=1)
        c.setStrokeColor(WHITE)
        c.setLineWidth(1.3)
        p = c.beginPath()
        p.moveTo(cx - radius * 0.45, cy - radius * 0.02)
        p.lineTo(cx - radius * 0.1, cy - radius * 0.38)
        p.lineTo(cx + radius * 0.48, cy + radius * 0.35)
        c.drawPath(p, stroke=1, fill=0)
    elif status in ("high", "low", "alert"):
        c.setFillColor(RED if status != "low" else BLUE)
        c.circle(cx, cy, radius, stroke=0, fill=1)
        c.setFillColor(WHITE)
        c.setFont(_FONTS["bold"], radius * 1.45)
        c.drawCentredString(cx, cy - radius * 0.48, "!")
    else:
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.circle(cx, cy, radius, stroke=0, fill=1)
        c.setStrokeColor(WHITE)
        c.setLineWidth(1.2)
        c.line(cx - radius * 0.4, cy, cx + radius * 0.4, cy)
    c.restoreState()


# =======================================
# Shared Header, Footer, Patient Card, Banner & Infographic Widgets
# =======================================

def draw_header_footer(c, width, height, arabic_available=True):
    header_height = 118
    footer_height = 66

    header_reader, header_opaque = _get_image_reader(_asset("header_bg.jpg"))
    if header_reader:
        c.drawImage(header_reader, 0, height - 134, width=width, height=134, preserveAspectRatio=False, mask=None if header_opaque else "auto")
    elif os.path.exists(HEADER_IMAGE_PATH):
        legacy_reader, legacy_opaque = _get_image_reader(HEADER_IMAGE_PATH)
        c.drawImage(legacy_reader, 0, height - header_height, width=width, height=header_height, preserveAspectRatio=False, mask=None if legacy_opaque else "auto")
    else:
        c.saveState()
        c.setFillColor(NAVY)
        c.rect(0, height - 10, width, 10, stroke=0, fill=1)
        c.setFillColor(SKY)
        c.rect(0, height - 13, width, 3, stroke=0, fill=1)
        c.restoreState()

    logo_reader, logo_opaque = _get_image_reader(_asset("lab_logo.png"))
    text_x = 84
    if logo_reader:
        c.drawImage(logo_reader, 20, height - 88, width=58, height=58, preserveAspectRatio=True, mask=None if logo_opaque else "auto")
    else:
        text_x = 24

    name_str = LAB_NAME_EN or "Laboratory System"
    name_size = _fit_font_size(name_str, _FONTS["bold"], 21, 196, min_size=12.5)
    c.setFillColor(NAVY)
    c.setFont(_FONTS["bold"], name_size)
    c.drawString(text_x, height - 50, name_str)

    if LAB_SUBTITLE:
        c.setFillColor(BLUE)
        c.setFont(_FONTS["bold"], 11.5)
        c.drawString(text_x, height - 66, LAB_SUBTITLE)
    if LAB_TAGLINE:
        c.setFillColor(colors.HexColor("#1D4E89"))
        c.setFont(_FONTS["italic"], 9.5)
        c.drawString(text_x, height - 81, LAB_TAGLINE)

    contact_lines = []
    if LAB_ADDRESS:
        contact_lines.append(("pin", LAB_ADDRESS))
    if LAB_PHONE:
        contact_lines.append(("phone", LAB_PHONE))
    if LAB_EMAIL:
        contact_lines.append(("mail", LAB_EMAIL))
    elif LAB_LICENSE_EN:
        contact_lines.append(("mail", LAB_LICENSE_EN))

    if contact_lines:
        div_x = 286
        c.saveState()
        c.setStrokeColor(colors.HexColor("#94B8D7"))
        c.setLineWidth(1.0)
        c.line(div_x, height - 84, div_x, height - 30)
        c.restoreState()
        cy = height - 42
        for kind, val in contact_lines[:3]:
            if kind == "pin":
                _draw_pin_icon(c, div_x + 12, cy + 2.5, BLUE)
            elif kind == "phone":
                _draw_phone_icon(c, div_x + 12, cy + 2.5, BLUE)
            else:
                _draw_mail_icon(c, div_x + 12, cy + 2.5, BLUE)
            _draw_fitted_string(c, val, div_x + 23, cy - 1, 170, _FONTS["regular"], 8.6, color=NAVY)
            cy -= 17

    # Crisp vector curved wave footer
    c.saveState()
    p_sky = c.beginPath()
    p_sky.moveTo(0, 0)
    p_sky.lineTo(0, 62)
    p_sky.curveTo(width * 0.14, 46, width * 0.30, 56, width * 0.50, 56)
    p_sky.curveTo(width * 0.70, 56, width * 0.86, 46, width, 62)
    p_sky.lineTo(width, 0)
    p_sky.close()
    c.setFillColor(SKY)
    c.drawPath(p_sky, stroke=0, fill=1)

    p_w = c.beginPath()
    p_w.moveTo(0, 0)
    p_w.lineTo(0, 50)
    p_w.curveTo(width * 0.16, 40, width * 0.32, 50, width * 0.50, 50)
    p_w.curveTo(width * 0.68, 50, width * 0.84, 40, width, 50)
    p_w.lineTo(width, 0)
    p_w.close()
    c.setFillColor(WHITE)
    c.drawPath(p_w, stroke=0, fill=1)

    p_navy = c.beginPath()
    p_navy.moveTo(0, 0)
    p_navy.lineTo(0, 46)
    p_navy.curveTo(width * 0.16, 36, width * 0.32, 46, width * 0.50, 46)
    p_navy.curveTo(width * 0.68, 46, width * 0.84, 36, width, 46)
    p_navy.lineTo(width, 0)
    p_navy.close()
    c.setFillColor(NAVY)
    c.drawPath(p_navy, stroke=0, fill=1)

    c.setFillColor(colors.HexColor("#1D4E89"))
    for cx_bar, cy_bar, arm, thick in [
        (24, 22, 22, 7), (48, 34, 10, 3.5), (width - 24, 22, 22, 7), (width - 48, 34, 10, 3.5)
    ]:
        c.rect(cx_bar - arm / 2, cy_bar - thick / 2, arm, thick, stroke=0, fill=1)
        c.rect(cx_bar - thick / 2, cy_bar - arm / 2, thick, arm, stroke=0, fill=1)
    c.restoreState()

    tag = LAB_FOOTER_TAGLINE or "Stay Healthy... Stay Happy..."
    tag_font = _FONTS["italic"]
    tag_size = 13.0
    c.saveState()
    c.setFillColor(WHITE)
    c.setFont(tag_font, tag_size)
    tag_w = stringWidth(tag, tag_font, tag_size)
    c.drawCentredString(width / 2, 18, tag)

    c.setStrokeColor(colors.HexColor("#CBE8FA"))
    c.setLineWidth(1.25)
    base_y = 22
    lx = width / 2 - tag_w / 2 - 12
    p = c.beginPath()
    p.moveTo(lx - 82, base_y)
    p.lineTo(lx - 44, base_y)
    p.lineTo(lx - 39, base_y + 4)
    p.lineTo(lx - 34, base_y - 3)
    p.lineTo(lx - 28, base_y + 11)
    p.lineTo(lx - 22, base_y - 7)
    p.lineTo(lx - 17, base_y + 3)
    p.lineTo(lx - 13, base_y)
    p.lineTo(lx, base_y)
    c.drawPath(p, stroke=1, fill=0)

    rx = width / 2 + tag_w / 2 + 12
    p2 = c.beginPath()
    p2.moveTo(rx, base_y)
    p2.lineTo(rx + 13, base_y)
    p2.lineTo(rx + 17, base_y + 4)
    p2.lineTo(rx + 22, base_y - 3)
    p2.lineTo(rx + 28, base_y + 11)
    p2.lineTo(rx + 34, base_y - 7)
    p2.lineTo(rx + 39, base_y + 3)
    p2.lineTo(rx + 44, base_y)
    p2.lineTo(rx + 82, base_y)
    c.drawPath(p2, stroke=1, fill=0)
    c.restoreState()

    return header_height, footer_height


def draw_patient_info_boxes(
    c, patient_data, y_start, width, arabic_available=True,
    analysis_type="GENERAL", analysis_id=None, report_date=None
):
    card_x, card_w, card_h = 20, width - 40, 68
    card_y = y_start - card_h

    c.saveState()
    c.setFillColor(ICE)
    c.setStrokeColor(BORDER)
    c.setLineWidth(1.0)
    c.roundRect(card_x, card_y, card_w, card_h, 9, stroke=1, fill=1)
    c.restoreState()

    _draw_patient_avatar(c, card_x + 30, card_y + card_h / 2)

    name = patient_data[0] or "—"
    age_val = str(patient_data[3]).strip() if patient_data[3] not in (None, "") else ""
    gender_val = str(patient_data[4]).strip() if patient_data[4] else ""
    age_gender = f"{age_val} Years / {gender_val}" if age_val and gender_val else (f"{age_val} Years" if age_val else (gender_val or "—"))
    doctor = str(patient_data[5]).strip() if patient_data[5] else "Dr. Self"
    sample_type = SAMPLE_TYPES.get(analysis_type, "Clinical Sample")

    ry = card_y + card_h - 15
    for lbl, val, is_bold in [
        ("Patient Name", name, True),
        ("Age / Gender", age_gender, False),
        ("Ref. By", doctor, False),
        ("Sample Type", sample_type, False),
    ]:
        c.setFillColor(TEXT_MID)
        c.setFont(_FONTS["regular"], 8.5)
        c.drawString(card_x + 58, ry, lbl)
        c.drawString(card_x + 123, ry, ":")
        _draw_fitted_string(
            c, val, card_x + 131, ry, 152,
            _FONTS["bold"] if is_bold else _FONTS["regular"],
            9.2 if is_bold else 8.7,
            color=NAVY if is_bold else TEXT_DARK,
        )
        ry -= 14.5

    div_x = card_x + 292
    c.saveState()
    c.setStrokeColor(BORDER)
    c.setLineWidth(1.0)
    c.line(div_x, card_y + 10, div_x, card_y + card_h - 10)
    c.restoreState()

    _draw_calendar_icon(c, div_x + 12, card_y + (card_h - 26) / 2, size=26)

    lab_no = _make_lab_no(analysis_type, patient_data[6], analysis_id)
    col_date = _safe_date_display(patient_data[6], include_time=True)
    rep_date = _safe_date_display(report_date or datetime.now().strftime("%Y-%m-%d %I:%M %p"), include_time=True)

    ry = card_y + card_h - 20
    for lbl, val, is_bold in [
        ("Lab No.", lab_no, True),
        ("Date of Collection", col_date, False),
        ("Date of Reporting", rep_date, False),
    ]:
        c.setFillColor(TEXT_MID)
        c.setFont(_FONTS["regular"], 8.3)
        c.drawString(div_x + 48, ry, lbl)
        c.drawString(div_x + 128, ry, ":")
        _draw_fitted_string(
            c, val, div_x + 135, ry, 120,
            _FONTS["bold"] if is_bold else _FONTS["regular"],
            8.6, color=NAVY if is_bold else TEXT_DARK,
        )
        ry -= 16

    return card_y - 9


def draw_analysis_title_box(c, title, y, width, subtitle=None):
    bar_x, bar_w, bar_h = 20, width - 40, 27
    bar_y = y - bar_h

    c.saveState()
    c.setFillColor(NAVY)
    c.roundRect(bar_x, bar_y, bar_w, bar_h, 13.5, stroke=0, fill=1)
    c.restoreState()

    display_title = str(title or "LABORATORY REPORT").upper()
    t_size = _fit_font_size(display_title, _FONTS["bold"], 15.0, bar_w - 30, min_size=10)
    c.setFillColor(WHITE)
    c.setFont(_FONTS["bold"], t_size)
    c.drawCentredString(width / 2, bar_y + 8.0, display_title)

    cur_y = bar_y - 13
    if subtitle:
        spaced = " ".join(list(subtitle.upper().replace(" ", "  ")))
        c.setFont(_FONTS["bold"], 8.6)
        sw = stringWidth(spaced, _FONTS["bold"], 8.6)
        c.setFillColor(NAVY)
        c.drawCentredString(width / 2, cur_y, spaced)
        c.saveState()
        c.setStrokeColor(BLUE)
        c.setLineWidth(1.0)
        c.line(width / 2 - sw / 2 - 56, cur_y + 2.8, width / 2 - sw / 2 - 12, cur_y + 2.8)
        c.line(width / 2 + sw / 2 + 12, cur_y + 2.8, width / 2 + sw / 2 + 56, cur_y + 2.8)
        c.restoreState()
        cur_y -= 9

    return cur_y


def _draw_table_header(c, x, y, col_specs, height=22):
    total_w = sum(w for _, w, _ in col_specs)
    c.saveState()
    c.setFillColor(BLUE)
    c.roundRect(x, y - height, total_w, height, 4, stroke=0, fill=1)
    c.rect(x, y - height, total_w, 5, stroke=0, fill=1)
    c.setFillColor(WHITE)
    c.setFont(_FONTS["bold"], 9.2)
    cx = x
    for idx, (label, cw, align) in enumerate(col_specs):
        if idx > 0:
            c.setStrokeColor(colors.HexColor("#3E7EC2"))
            c.setLineWidth(0.6)
            c.line(cx, y - height, cx, y)
        if align == "center":
            c.drawCentredString(cx + cw / 2, y - height + 7, label)
        else:
            c.drawString(cx + 8, y - height + 7, label)
        cx += cw
    c.restoreState()
    return y - height


def _draw_sidebar_info_card(c, x, y_top, w, h, img_name, title, bullets, bg, border_col, title_col):
    y_bot = y_top - h
    c.saveState()
    c.setFillColor(bg)
    c.setStrokeColor(border_col)
    c.setLineWidth(0.9)
    c.roundRect(x, y_bot, w, h, 8, stroke=1, fill=1)
    c.restoreState()

    text_x, text_w = x + 8, w - 14
    if _draw_rounded_image(c, img_name, x + 6, y_bot + 7, 50, h - 14, radius=5.5):
        text_x, text_w = x + 61, w - 67

    c.setFillColor(title_col)
    c.setFont(_FONTS["bold"], _fit_font_size(title, _FONTS["bold"], 7.9, text_w, min_size=6.6))
    c.drawString(text_x, y_top - 16, title)

    by = y_top - 29
    for b in bullets:
        wrapped = _wrap_text(b, _FONTS["regular"], 6.6, text_w - 7)
        for idx, line in enumerate(wrapped[:2]):
            if idx == 0:
                c.setFillColor(title_col)
                c.circle(text_x + 2, by + 2.2, 1.4, stroke=0, fill=1)
            c.setFillColor(TEXT_DARK)
            c.setFont(_FONTS["regular"], 6.6)
            c.drawString(text_x + 6.5, by, line)
            by -= 8.8
        by -= 2.2


def _draw_report_sidebar(c, side_x, top_y, side_w, shows_bot, profile, summary_items, overall_status, overall_text):
    """Draw About card + 3 illustrated info cards + dynamic 'What Your Report Shows?' card."""
    sy = top_y

    # Card 1: About
    about_h = 84
    c.saveState()
    c.setFillColor(WHITE)
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.9)
    c.roundRect(side_x, sy - about_h, side_w, about_h, 8, stroke=1, fill=1)
    c.setFillColor(NAVY)
    c.roundRect(side_x, sy - 22, side_w, 22, 8, stroke=0, fill=1)
    c.rect(side_x, sy - 22, side_w, 7, stroke=0, fill=1)
    c.setFillColor(WHITE)
    c.circle(side_x + 17, sy - 11, 5.8, stroke=0, fill=1)
    c.setFillColor(NAVY)
    c.setFont(_FONTS["bold_italic"], 8.0)
    c.drawCentredString(side_x + 17, sy - 13.7, "i")
    c.setFillColor(WHITE)
    about_t = profile["about_title"]
    c.setFont(_FONTS["bold"], _fit_font_size(about_t, _FONTS["bold"], 10.0, side_w - 34, min_size=7.8))
    c.drawString(side_x + 28, sy - 14.5, about_t)
    c.restoreState()

    about_lines = _wrap_text(profile["about_text"], _FONTS["regular"], 7.3, side_w - 16)
    ay = sy - 34
    c.setFillColor(TEXT_DARK)
    c.setFont(_FONTS["regular"], 7.3)
    for line in about_lines[:5]:
        c.drawString(side_x + 8, ay, line)
        ay -= 10.2
    sy -= about_h + 7

    # Cards 2–4: 3 illustrated cards
    card_h = 62
    for img_name, title, bullets, (bg, bd, tc) in profile["cards"]:
        _draw_sidebar_info_card(c, side_x, sy, side_w, card_h, img_name, title, bullets, bg, bd, tc)
        sy -= card_h + 7
    sy -= 2

    # Card 5: What Your Report Shows?
    shows_h = sy - shows_bot
    c.saveState()
    c.setFillColor(WHITE)
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.9)
    c.roundRect(side_x, shows_bot, side_w, shows_h, 8, stroke=1, fill=1)
    c.setFillColor(NAVY)
    c.roundRect(side_x, sy - 22, side_w, 22, 8, stroke=0, fill=1)
    c.rect(side_x, sy - 22, side_w, 7, stroke=0, fill=1)
    c.setFillColor(WHITE)
    c.setFont(_FONTS["bold"], 8.7)
    c.drawCentredString(side_x + side_w / 2, sy - 14.5, "What Your Report Shows?")
    c.restoreState()

    pill_y, pill_h = shows_bot + 9, 40
    items = summary_items[:5]
    item_space = (sy - 28) - (pill_y + pill_h + 6)
    step = item_space / max(1, len(items))
    iy = sy - 33 - (step - 11) * 0.35
    for label, st, word in items:
        _draw_status_circle(c, side_x + 12, iy + 2.5, radius=4.4, status=st)
        _draw_fitted_string(
            c, f"{label} – {word}", side_x + 21, iy, side_w - 27,
            _FONTS["bold"] if st in ("high", "low", "alert") else _FONTS["regular"],
            7.0, color=RED if st == "high" else (BLUE if st == "low" else TEXT_DARK),
        )
        iy -= step

    if overall_status == "normal":
        ov_bg, ov_bd = GREEN_BG, GREEN
    elif overall_status in ("high", "low", "alert"):
        ov_bg, ov_bd = RED_BG, RED
    else:
        ov_bg, ov_bd = ICE, BORDER

    c.saveState()
    c.setFillColor(ov_bg)
    c.setStrokeColor(ov_bd)
    c.setLineWidth(1.0)
    c.roundRect(side_x + 7, pill_y, side_w - 14, pill_h, 7, stroke=1, fill=1)
    c.restoreState()
    _draw_status_circle(c, side_x + 21, pill_y + pill_h / 2, radius=8.2, status=overall_status)
    ov_lines = _wrap_text(overall_text, _FONTS["bold"], 7.0, side_w - 44)
    oy = pill_y + pill_h / 2 + (len(ov_lines) - 1) * 4.6 - 2.3
    c.setFillColor(TEXT_DARK)
    c.setFont(_FONTS["bold"], 7.0)
    for line in ov_lines[:3]:
        c.drawString(side_x + 33, oy, line)
        oy -= 9.3


def _draw_bottom_strip(c, x, strip_bot, strip_w, strip_top, profile):
    """Draw the bottom-left illustrated educational panel (4 or 5 tiles)."""
    strip_h = strip_top - strip_bot
    c.saveState()
    c.setFillColor(WHITE)
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.9)
    c.roundRect(x, strip_bot, strip_w, strip_h, 8, stroke=1, fill=1)

    tab_w = min(220, max(168, stringWidth(profile["strip_title"], _FONTS["bold"], 10.0) + 26))
    c.setFillColor(NAVY)
    c.roundRect(x, strip_top - 21, tab_w, 21, 7, stroke=0, fill=1)
    c.rect(x, strip_top - 21, tab_w, 7, stroke=0, fill=1)
    c.rect(x + tab_w - 8, strip_top - 21, 8, 21, stroke=0, fill=1)
    c.restoreState()

    c.setFillColor(WHITE)
    c.setFont(_FONTS["bold"], 10.0)
    c.drawString(x + 12, strip_top - 14.0, profile["strip_title"])

    intro_lines = _wrap_text(profile["strip_intro"], _FONTS["regular"], 7.5, strip_w - 22)
    c.setFillColor(TEXT_DARK)
    c.setFont(_FONTS["regular"], 7.5)
    c.drawString(x + 12, strip_top - 32.5, intro_lines[0] if intro_lines else "")

    items = profile["strip_items"]
    n = len(items)
    cell_w = strip_w / max(1, n)
    img_h = min(56, max(36, strip_h - 64))
    img_w = img_h if n >= 5 else min(74, img_h * 1.32)
    img_y = strip_bot + 27.5
    for idx, (img_name, title, subtitle) in enumerate(items):
        cx = x + idx * cell_w + cell_w / 2
        if idx > 0:
            c.saveState()
            c.setStrokeColor(colors.HexColor("#CBD5E1"))
            c.setLineWidth(0.7)
            c.line(x + idx * cell_w, strip_bot + 8, x + idx * cell_w, strip_top - 38)
            c.restoreState()
        if n >= 5:
            # TLC cells sit on pure white — draw JPEG directly (no clip/mask overhead)
            cell_reader, cell_opaque = _get_image_reader(_asset(img_name))
            if cell_reader:
                c.drawImage(cell_reader, cx - img_w / 2, img_y, width=img_w, height=img_h, preserveAspectRatio=True, anchor="c", mask=None if cell_opaque else "auto")
        else:
            _draw_rounded_image(c, img_name, cx - img_w / 2, img_y, img_w, img_h, radius=6.5)
        _draw_fitted_string(c, title, cx, strip_bot + 16.5, cell_w - 8, _FONTS["bold"], 7.7, "center", NAVY)
        _draw_fitted_string(c, subtitle, cx, strip_bot + 6.8, cell_w - 8, _FONTS["regular"], 6.9, "center", TEXT_MID)


def _draw_compact_note(c, text, x, y_bot, w):
    c.saveState()
    c.setFillColor(ICE)
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.7)
    c.roundRect(x, y_bot, w, 17, 4, stroke=1, fill=1)
    c.restoreState()
    c.setFillColor(NAVY)
    c.setFont(_FONTS["bold"], 7.5)
    c.drawString(x + 7, y_bot + 5.5, "Note:")
    _draw_fitted_string(c, str(text).replace("\n", " "), x + 32, y_bot + 5.5, w - 40, _FONTS["regular"], 7.4, color=TEXT_DARK)


def draw_lab_comment_box(c, lab_comment, y, width, arabic_available=True):
    box_x, box_w, header_h, body_h = 20, width - 40, 18, 48
    c.saveState()
    c.setFillColor(ICE)
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.9)
    c.roundRect(box_x, y - header_h - body_h, box_w, header_h + body_h, 6, stroke=1, fill=1)
    c.setFillColor(NAVY)
    c.roundRect(box_x, y - header_h, 118, header_h, 6, stroke=0, fill=1)
    c.rect(box_x, y - header_h, 118, 6, stroke=0, fill=1)
    c.rect(box_x + 110, y - header_h, 8, header_h, stroke=0, fill=1)
    c.restoreState()

    c.setFillColor(WHITE)
    c.setFont(_FONTS["bold"], 8.8)
    c.drawString(box_x + 10, y - 12.5, "Lab Comment")

    if lab_comment:
        is_rtl = _has_rtl(lab_comment)
        lines = _wrap_text(_fmt_text(lab_comment), _FONTS["regular"], 9.0, box_w - 20)
        ty = y - header_h - 14
        c.setFillColor(TEXT_DARK)
        c.setFont(_FONTS["regular"], 9.0)
        for line in lines[:3]:
            if is_rtl:
                c.drawRightString(box_x + box_w - 10, ty, line)
            else:
                c.drawString(box_x + 10, ty, line)
            ty -= 12.5
    return y - header_h - body_h - 10


def draw_date_signature_boxes(
    c, y_pos, width, qr_payload=None, is_cloud=False,
    lab_no="", verify_code="", settings=None
):
    """Draw compact bottom Verification QR + Digital Signature + Printed footer bar."""
    s = settings if settings is not None else load_lab_settings()
    bar_bot = max(59, y_pos)
    bar_top = bar_bot + 56
    qr_on = bool(s.get("qr_enabled", True)) and bool(qr_payload)

    c.saveState()
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.75)
    c.line(20, bar_top, width - 20, bar_top)
    c.restoreState()

    # Right corner: Large, ultra-scannable pure vector QR code (54pt = ~19mm with 4-mod quiet zone)
    qr_size = 54
    qr_x = width - 20 - qr_size
    sig_right = width - 24
    if qr_on and _draw_qr_code(c, qr_payload, qr_x, bar_bot + 1, size=qr_size):
        cap_x = qr_x - 6
        c.saveState()
        c.setFillColor(NAVY)
        c.setFont(_FONTS["bold"], 7.3)
        c.drawRightString(cap_x, bar_bot + 36, "Scan to Verify")
        c.setFillColor(BLUE if is_cloud else TEXT_MID)
        c.setFont(_FONTS["bold"] if is_cloud else _FONTS["regular"], 6.7)
        c.drawRightString(cap_x, bar_bot + 26, "Full PDF Online" if is_cloud else "Offline Summary")
        if verify_code and not is_cloud:
            c.setFillColor(TEXT_MID)
            c.setFont(_FONTS["regular"], 6.2)
            c.drawRightString(cap_x, bar_bot + 16, f"Code: {verify_code}")
        c.restoreState()
        sig_right = qr_x - 74

    # Middle-right: Optional Stamp + Digital Signature image + Authorized Signatory line
    sig_w = 118
    sig_left = sig_right - sig_w
    line_y = bar_bot + 17.5

    if s.get("show_signature", True):
        stamp_path = _find_optional_data_image(s.get("stamp_image_path", ""), "stamp")
        if stamp_path:
            stamp_reader, stamp_opaque = _get_image_reader(stamp_path)
            if stamp_reader:
                c.drawImage(
                    stamp_reader, sig_left - 24, bar_bot + 9, width=32, height=32,
                    preserveAspectRatio=True, anchor="c", mask=None if stamp_opaque else "auto"
                )
        sig_path = _find_optional_data_image(s.get("signature_image_path", ""), "signature")
        if sig_path:
            sig_reader, sig_opaque = _get_image_reader(sig_path)
            if sig_reader:
                c.drawImage(
                    sig_reader, sig_left + 8, line_y + 2, width=sig_w - 16, height=26,
                    preserveAspectRatio=True, anchor="c", mask=None if sig_opaque else "auto"
                )

    c.saveState()
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.75)
    c.line(sig_left, line_y, sig_right, line_y)
    c.restoreState()

    sig_name = str(s.get("signatory_name") or "").strip() or "Authorized Signatory"
    sig_title = str(s.get("signatory_title") or "").strip()
    _draw_fitted_string(
        c, sig_name, sig_left + sig_w / 2, bar_bot + 8.5 if sig_title else bar_bot + 7.2,
        sig_w, _FONTS["bold"], 7.6, "center", NAVY
    )
    if sig_title:
        _draw_fitted_string(
            c, sig_title, sig_left + sig_w / 2, bar_bot + 1.5,
            sig_w, _FONTS["regular"], 6.4, "center", TEXT_MID
        )

    # Left side: Printed timestamp, Lab No., and concise authenticity note
    left_max_w = max(120, sig_left - 50)
    c.saveState()
    c.setFillColor(NAVY)
    c.setFont(_FONTS["bold"], 7.6)
    c.drawString(22, bar_bot + 34, "Printed:")
    c.setFillColor(TEXT_MID)
    c.setFont(_FONTS["regular"], 7.6)
    c.drawString(56, bar_bot + 34, datetime.now().strftime("%d-%m-%Y  %I:%M %p"))
    if lab_no:
        c.setFillColor(NAVY)
        c.setFont(_FONTS["bold"], 7.5)
        c.drawString(22, bar_bot + 21.5, "Lab No.:")
        _draw_fitted_string(c, lab_no, 56, bar_bot + 21.5, left_max_w - 34, _FONTS["regular"], 7.5, color=TEXT_DARK)
    verify_note = (
        "Online PDF linked via secure QR code."
        if (qr_on and is_cloud)
        else ("Scan QR code for offline report verification summary." if qr_on else "Computer-generated diagnostic laboratory report.")
    )
    _draw_fitted_string(c, verify_note, 22, bar_bot + 9, left_max_w, _FONTS["italic"], 6.8, color=TEXT_MID)
    c.restoreState()


def _build_generic_summary(evaluated_rows, report_label="report"):
    """Build up to 5 dynamic status items & overall pill from [(label, status), ...]."""
    checked = [(lbl, st) for lbl, st in evaluated_rows if st is not None]
    items = []
    # Prioritize abnormal items first so they are never hidden
    abnormal = [(lbl, st) for lbl, st in checked if st in ("high", "low", "alert")]
    normal = [(lbl, st) for lbl, st in checked if st == "normal"]
    for lbl, st in (abnormal + normal)[:5]:
        word = "High" if st == "high" else ("Low" if st == "low" else ("Normal" if st == "normal" else "Abnormal"))
        items.append((lbl, st, word))
    if not items:
        for lbl, _ in evaluated_rows[:5]:
            items.append((lbl, None, "Pending"))
    if not items:
        items = [("Test Values", None, "Pending")]

    if not checked:
        return items, None, f"Overall: Enter values with ranges to evaluate this {report_label}."
    if abnormal:
        return items, "alert", "Overall: Some values are out of range. Consult a doctor."
    return items, "normal", f"Overall: All evaluated values are within normal limits."


# =======================================
# 1. HEMATOLOGY / CBC — Full Signature Infographic
# =======================================

def draw_cbc_report(c, results, lab_comment, y, width, height, footer_height, arabic_available):
    y = draw_analysis_title_box(c, ANALYSIS_DISPLAY_NAMES["HEMATOLOGY"], y, width, ANALYSIS_SUBTITLES["HEMATOLOGY"])
    top_y = y - 2
    profile = REPORT_INFOGRAPHICS["HEMATOLOGY"]

    saved_map, custom_rows = {}, []
    for r in results:
        raw_name, val = str(r[0] or "").strip(), str(r[1] or "").strip()
        unit = str(r[2] or "").strip() if len(r) > 2 and r[2] else ""
        rng = str(r[3] or "").strip() if len(r) > 3 and r[3] else ""
        if (r[4] if len(r) > 4 else "template") == "custom":
            custom_rows.append((raw_name, val, unit, rng))
        else:
            norm = CBC_KEY_ALIASES.get(re.sub(r"[\s/()-]+", "_", raw_name.lower()).strip("_"),
                                       re.sub(r"[\s/()-]+", "_", raw_name.lower()).strip("_"))
            saved_map[norm] = (val, unit, rng)

    table_x = 20
    col_widths = [182, 62, 66, 90]
    table_w = sum(col_widths)
    side_x = table_x + table_w + 9
    side_w = (width - 20) - side_x

    rows_to_draw, status_by_key = [], {}
    for key, label, def_unit, def_range, is_sub in CBC_TEMPLATE_ROWS:
        val, unit, rng = saved_map.get(key, ("", def_unit, def_range))
        unit, rng = unit or def_unit, rng or def_range
        st = _eval_range_status(val, rng)
        status_by_key[key] = st
        rows_to_draw.append((label, val, unit, rng, is_sub, st))
    for raw_name, val, unit, rng in custom_rows:
        rows_to_draw.append((raw_name, val, unit, rng, False, _eval_range_status(val, rng)))

    cur_y = _draw_table_header(c, table_x, top_y, [
        ("Parameter", col_widths[0], "left"), ("Result", col_widths[1], "center"),
        ("Unit", col_widths[2], "center"), ("Reference Range", col_widths[3], "center"),
    ], height=22)

    row_h = 19.6 if len(rows_to_draw) <= 15 else max(14.0, (top_y - 22 - 246) / len(rows_to_draw))
    table_start_y = cur_y
    for i, (label, val, unit, rng, is_sub, st) in enumerate(rows_to_draw):
        row_bot = cur_y - row_h
        if row_bot < 236:
            break
        c.saveState()
        c.setFillColor(ZEBRA if i % 2 == 1 else WHITE)
        c.rect(table_x, row_bot, table_w, row_h, stroke=0, fill=1)
        c.setStrokeColor(GRID)
        c.setLineWidth(0.55)
        c.line(table_x, row_bot, table_x + table_w, row_bot)
        vx = table_x
        for cw in col_widths[:-1]:
            vx += cw
            c.line(vx, row_bot, vx, cur_y)
        c.restoreState()

        ty = row_bot + (row_h - 7) / 2 + 1
        if is_sub:
            c.setFillColor(BLUE)
            c.circle(table_x + 15, ty + 2.8, 2.1, stroke=0, fill=1)
            _draw_fitted_string(c, label, table_x + 23, ty, col_widths[0] - 28, _FONTS["bold_italic"], 8.8, color=TEXT_MID)
        else:
            _draw_fitted_string(c, label, table_x + 8, ty, col_widths[0] - 13, _FONTS["bold"], 9.1, color=TEXT_DARK)

        disp_val = f"{val} H" if st == "high" else (f"{val} L" if st == "low" else val)
        val_col = RED if st == "high" else (BLUE if st == "low" else TEXT_DARK)
        _draw_fitted_string(c, disp_val, table_x + col_widths[0] + col_widths[1] / 2, ty, col_widths[1] - 6, _FONTS["bold"], 9.3, "center", val_col)
        _draw_fitted_string(c, unit, table_x + col_widths[0] + col_widths[1] + col_widths[2] / 2, ty, col_widths[2] - 6, _FONTS["regular"], 8.7, "center", TEXT_MID)
        _draw_fitted_string(c, rng, table_x + col_widths[0] + col_widths[1] + col_widths[2] + col_widths[3] / 2, ty, col_widths[3] - 6, _FONTS["regular"], 8.7, "center", TEXT_MID)
        cur_y = row_bot

    c.saveState()
    c.setStrokeColor(BORDER)
    c.setLineWidth(1.0)
    c.rect(table_x, cur_y, table_w, table_start_y - cur_y, stroke=1, fill=0)
    c.restoreState()

    def _grp(keys):
        vals = [status_by_key.get(k) for k in keys if status_by_key.get(k) is not None]
        if not vals:
            return None, "Pending"
        if all(v == "normal" for v in vals):
            return "normal", "Normal"
        if any(v == "high" for v in vals) and any(v == "low" for v in vals):
            return "alert", "Mixed"
        return ("high", "High") if any(v == "high" for v in vals) else ("low", "Low")

    hb_s, hb_w = _grp(["hb", "rbc", "hct"])
    wb_s, wb_w = _grp(["wbc"])
    dl_s, _ = _grp(["neutrophils", "lymphocytes", "monocytes", "eosinophils", "basophils"])
    pl_s, pl_w = _grp(["platelets"])
    mp_s, mp_w = _grp(["mpv"])
    summary_items = [
        ("Hemoglobin, RBC, Hct", hb_s, hb_w),
        ("WBC Count", wb_s, wb_w),
        ("Differential Count", dl_s, "Within Range" if dl_s == "normal" else ("Out of Range" if dl_s else "Pending")),
        ("Platelet Count", pl_s, pl_w),
        ("MPV", mp_s, mp_w),
    ]
    all_checked = [s for s in status_by_key.values() if s is not None]
    if not all_checked:
        ov_st, ov_txt = None, "Overall: Enter test values to evaluate this CBC report."
    elif all(s == "normal" for s in all_checked):
        ov_st, ov_txt = "normal", "Overall: Your CBC report is within normal limits."
    else:
        ov_st, ov_txt = "alert", "Overall: Some values are out of range. Consult a doctor."

    strip_bot = 136 if lab_comment else 118
    _draw_report_sidebar(c, side_x, top_y, side_w, strip_bot, profile, summary_items, ov_st, ov_txt)
    _draw_bottom_strip(c, table_x, strip_bot, table_w, min(cur_y - 11, 240), profile)
    if lab_comment:
        _draw_compact_note(c, lab_comment, table_x, 116, width - 40)


# =======================================
# 2. Universal Infographic 4-Column Table (Chemistry, Hormones, Serology, Tumor, General)
# =======================================

def draw_general_analysis(
    c, analysis_name, results, lab_comment, y, width, height, footer_height,
    arabic_available, patient_data=None, subtitle=None, analysis_type="GENERAL",
    analysis_id=None, custom_name="", qr_footer=None
):
    profile = _resolve_profile(analysis_type, custom_name or analysis_name)
    y = draw_analysis_title_box(c, analysis_name, y, width, subtitle)
    top_y = y - 2

    table_x = 20
    col_widths = [166, 70, 68, 96]  # total = 400pt
    table_w = sum(col_widths)
    side_x = table_x + table_w + 9
    side_w = (width - 20) - side_x
    specs = [
        ("Parameter", col_widths[0], "left"), ("Result", col_widths[1], "center"),
        ("Unit", col_widths[2], "center"), ("Reference Range", col_widths[3], "center"),
    ]

    cur_y = _draw_table_header(c, table_x, top_y, specs, height=22)
    table_start_y = cur_y
    row_h = 20.5
    max_page1_rows = 14
    page1_rows = results[:max_page1_rows]
    overflow_rows = results[max_page1_rows:]

    evaluated = []
    for r in results:
        label = _normalize_display_label(r[0])
        val = str(r[1] or "")
        rng = r[3] if len(r) > 3 and r[3] else ""
        evaluated.append((label, _eval_range_status(val, rng)))

    if not page1_rows:
        # Empty placeholder rows so table still looks neat
        c.saveState()
        c.setFillColor(ZEBRA)
        c.rect(table_x, cur_y - 44, table_w, 44, stroke=0, fill=1)
        c.restoreState()
        _draw_fitted_string(c, "No results recorded yet.", table_x + table_w / 2, cur_y - 25, table_w - 20, _FONTS["italic"], 9.2, "center", TEXT_MID)
        cur_y -= 44
    else:
        for i, r in enumerate(page1_rows):
            rb = cur_y - row_h
            label = _normalize_display_label(r[0])
            val = str(r[1] or "")
            unit = r[2] if len(r) > 2 and r[2] else ""
            rng = r[3] if len(r) > 3 and r[3] else ""
            st = _eval_range_status(val, rng)
            disp_val = f"{val} H" if st == "high" else (f"{val} L" if st == "low" else val)
            val_col = RED if st == "high" else (BLUE if st == "low" else TEXT_DARK)

            c.saveState()
            c.setFillColor(ZEBRA if i % 2 == 1 else WHITE)
            c.rect(table_x, rb, table_w, row_h, stroke=0, fill=1)
            c.setStrokeColor(GRID)
            c.setLineWidth(0.55)
            c.line(table_x, rb, table_x + table_w, rb)
            vx = table_x
            for cw in col_widths[:-1]:
                vx += cw
                c.line(vx, rb, vx, cur_y)
            c.restoreState()

            ty = rb + 6.5
            _draw_fitted_string(c, label, table_x + 8, ty, col_widths[0] - 12, _FONTS["bold"], 8.9, color=TEXT_DARK)
            _draw_fitted_string(c, disp_val, table_x + col_widths[0] + col_widths[1] / 2, ty, col_widths[1] - 6, _FONTS["bold"], 9.1, "center", val_col)
            _draw_fitted_string(c, unit, table_x + col_widths[0] + col_widths[1] + col_widths[2] / 2, ty, col_widths[2] - 6, _FONTS["regular"], 8.6, "center", TEXT_MID)
            _draw_fitted_string(c, rng, table_x + col_widths[0] + col_widths[1] + col_widths[2] + col_widths[3] / 2, ty, col_widths[3] - 6, _FONTS["regular"], 8.5, "center", TEXT_MID)
            cur_y = rb

    c.saveState()
    c.setStrokeColor(BORDER)
    c.setLineWidth(1.0)
    c.rect(table_x, cur_y, table_w, table_start_y - cur_y, stroke=1, fill=0)
    c.restoreState()

    if overflow_rows:
        c.setFillColor(TEXT_MID)
        c.setFont(_FONTS["italic"], 7.6)
        c.drawRightString(table_x + table_w, cur_y - 10, f"Continued on page 2 ({len(overflow_rows)} more parameter(s)) →")

    summary_items, ov_st, ov_txt = _build_generic_summary(evaluated, "report")
    strip_bot = 136 if lab_comment else 118
    _draw_report_sidebar(c, side_x, top_y, side_w, strip_bot, profile, summary_items, ov_st, ov_txt)
    _draw_bottom_strip(c, table_x, strip_bot, table_w, min(cur_y - 16 if overflow_rows else cur_y - 12, 238), profile)
    if lab_comment:
        _draw_compact_note(c, lab_comment, table_x, 116, width - 40)

    # Overflow continuation page (full width table)
    if overflow_rows:
        if qr_footer:
            draw_date_signature_boxes(c, 59, width, **qr_footer)
        else:
            draw_date_signature_boxes(c, 59, width)
        c.showPage()
        hh, footer_height = draw_header_footer(c, width, height, arabic_available)
        ny = height - hh - 10
        if patient_data:
            ny = draw_patient_info_boxes(c, patient_data, ny, width, arabic_available, analysis_type, analysis_id)
        ny = draw_analysis_title_box(c, f"{analysis_name} (CONTINUED)", ny, width, subtitle)
        full_cw = [215, 110, 95, width - 40 - 420]
        full_w = sum(full_cw)
        full_specs = [("Parameter", full_cw[0], "left"), ("Result", full_cw[1], "center"),
                      ("Unit", full_cw[2], "center"), ("Reference Range", full_cw[3], "center")]
        ny = _draw_table_header(c, 20, ny, full_specs, height=22)
        sy2 = ny
        for idx, r in enumerate(overflow_rows):
            if ny - 21 < footer_height + 58:
                c.setStrokeColor(BORDER)
                c.rect(20, ny, full_w, sy2 - ny, stroke=1, fill=0)
                if qr_footer:
                    draw_date_signature_boxes(c, 59, width, **qr_footer)
                else:
                    draw_date_signature_boxes(c, 59, width)
                c.showPage()
                hh, footer_height = draw_header_footer(c, width, height, arabic_available)
                ny = height - hh - 10
                ny = _draw_table_header(c, 20, ny, full_specs, height=22)
                sy2 = ny
            rb = ny - 21
            val = str(r[1] or "")
            rng = r[3] if len(r) > 3 and r[3] else ""
            st = _eval_range_status(val, rng)
            disp_val = f"{val} H" if st == "high" else (f"{val} L" if st == "low" else val)
            c.setFillColor(ZEBRA if idx % 2 == 1 else WHITE)
            c.rect(20, rb, full_w, 21, stroke=0, fill=1)
            c.setStrokeColor(GRID)
            c.line(20, rb, 20 + full_w, rb)
            vx = 20
            for cw in full_cw[:-1]:
                vx += cw
                c.line(vx, rb, vx, ny)
            _draw_fitted_string(c, _normalize_display_label(r[0]), 28, rb + 6.5, full_cw[0] - 14, _FONTS["bold"], 9.0)
            _draw_fitted_string(c, disp_val, 20 + full_cw[0] + full_cw[1] / 2, rb + 6.5, full_cw[1] - 8, _FONTS["bold"], 9.1, "center", RED if st == "high" else (BLUE if st == "low" else TEXT_DARK))
            _draw_fitted_string(c, r[2] if len(r) > 2 and r[2] else "", 20 + full_cw[0] + full_cw[1] + full_cw[2] / 2, rb + 6.5, full_cw[2] - 8, _FONTS["regular"], 8.7, "center", TEXT_MID)
            _draw_fitted_string(c, rng, 20 + full_cw[0] + full_cw[1] + full_cw[2] + full_cw[3] / 2, rb + 6.5, full_cw[3] - 8, _FONTS["regular"], 8.7, "center", TEXT_MID)
            ny = rb
        c.setStrokeColor(BORDER)
        c.rect(20, ny, full_w, sy2 - ny, stroke=1, fill=0)
        if lab_comment:
            draw_lab_comment_box(c, lab_comment, ny - 14, width, arabic_available)
        if qr_footer:
            draw_date_signature_boxes(c, 59, width, **qr_footer)
        else:
            draw_date_signature_boxes(c, 59, width)


# =======================================
# 3. Specialized Standalone Reports (with full sidebar & bottom strip!)
# =======================================

def draw_urine_analysis(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available):
    profile = REPORT_INFOGRAPHICS["URINE_ANALYSIS"]
    y = draw_analysis_title_box(c, ANALYSIS_DISPLAY_NAMES["URINE_ANALYSIS"], y, width, ANALYSIS_SUBTITLES["URINE_ANALYSIS"])
    top_y = y - 2

    results_dict = {}
    for r in results:
        if (r[4] if len(r) > 4 else 'template') != 'custom':
            unit = r[2] if len(r) > 2 and r[2] else ""
            results_dict[re.sub(r'[\s/]+', '_', str(r[0]).lower()).strip('_')] = f"{r[1]} {unit}".strip()

    table_x, lw, rw, gap = 20, 95, 100, 10
    table_w = lw + rw + gap + lw + rw  # 400pt
    lx, rx = table_x, table_x + lw + rw + gap
    side_x = table_x + table_w + 9
    side_w = (width - 20) - side_x

    cur_y = min(
        _draw_table_header(c, lx, top_y, [("Physical / Chem", lw, "left"), ("Result", rw, "center")], height=22),
        _draw_table_header(c, rx, top_y, [("Microscopic", lw, "left"), ("Result", rw, "center")], height=22),
    )
    left_col = [
        ('color', 'Color'), ('appearance', 'Appearance'), ('specific_gravity', 'Sp. Gravity'),
        ('ph', 'pH'), ('glucose', 'Glucose'), ('protein', 'Protein'),
        ('ketones', 'Ketones'), ('bilirubin', 'Bilirubin'), ('urobilinogen', 'Urobilinogen'),
        ('blood', 'Blood'), ('nitrite', 'Nitrite'),
    ]
    right_col = [
        ('wbc_hpf', 'WBC / HPF'), ('rbc_hpf', 'RBC / HPF'), ('epithelial_cells_hpf', 'Epith. Cells'),
        ('casts_lpf', 'Casts / LPF'), ('crystals', 'Crystals'), ('mucous', 'Mucous'),
        ('amorphous', 'Amorphous'), ('bacteria', 'Bacteria'), ('yeast', 'Yeast'), ('parasites', 'Parasites'),
    ]
    row_h, start_y = 22.0, cur_y
    for i in range(max(len(left_col), len(right_col))):
        rb = cur_y - row_h
        bg = ZEBRA if i % 2 == 1 else WHITE
        for cx, col in [(lx, left_col), (rx, right_col)]:
            c.saveState()
            c.setFillColor(bg)
            c.rect(cx, rb, lw + rw, row_h, stroke=0, fill=1)
            c.setStrokeColor(GRID)
            c.line(cx, rb, cx + lw + rw, rb)
            c.line(cx + lw, rb, cx + lw, cur_y)
            c.restoreState()
            if i < len(col):
                k, disp = col[i]
                _draw_fitted_string(c, disp, cx + 6, rb + 7, lw - 10, _FONTS["bold"], 8.4)
                _draw_fitted_string(c, results_dict.get(k, ""), cx + lw + rw / 2, rb + 7, rw - 8, _FONTS["regular"], 8.6, "center")
        cur_y = rb
    c.saveState()
    c.setStrokeColor(BORDER)
    c.rect(lx, cur_y, lw + rw, start_y - cur_y, stroke=1, fill=0)
    c.rect(rx, cur_y, lw + rw, start_y - cur_y, stroke=1, fill=0)
    c.restoreState()

    chem_abn = any(w in str(results_dict.get(k, "")).lower() for k in ("glucose", "protein", "ketones", "bilirubin", "blood", "nitrite") for w in ("pos", "+", "trace"))
    micro_abn = any(w in str(results_dict.get(k, "")).lower() for k in ("bacteria", "yeast", "parasites") for w in ("pos", "present", "seen", "+"))
    has_phys = bool(results_dict.get("color") or results_dict.get("appearance") or results_dict.get("ph"))
    has_chem = any(results_dict.get(k) for k in ("glucose", "protein", "ketones", "bilirubin", "blood", "nitrite"))
    has_micro = any(results_dict.get(k) for k in ("wbc_hpf", "rbc_hpf", "bacteria", "yeast", "parasites"))
    summary_items = [
        ("Physical Exam", "normal" if has_phys else None, "Normal" if has_phys else "Pending"),
        ("Chemical Screen", "alert" if chem_abn else ("normal" if has_chem else None), "Abnormal" if chem_abn else ("Normal" if has_chem else "Pending")),
        ("Microscopy", "alert" if micro_abn else ("normal" if has_micro else None), "Findings" if micro_abn else ("Normal" if has_micro else "Pending")),
        ("Infection Markers", "high" if micro_abn else ("normal" if has_micro else None), "Check" if micro_abn else ("Clear" if has_micro else "Pending")),
    ]
    any_data = has_phys or has_chem or has_micro
    ov_st = "alert" if (chem_abn or micro_abn) else ("normal" if any_data else None)
    ov_txt = ("Overall: Abnormal urine findings detected. Consult a doctor." if ov_st == "alert"
              else ("Overall: Routine urinalysis appears within normal limits." if ov_st == "normal"
                    else "Overall: Enter urine findings to generate evaluation."))

    strip_bot = 136 if lab_comment else 118
    _draw_report_sidebar(c, side_x, top_y, side_w, strip_bot, profile, summary_items, ov_st, ov_txt)
    _draw_bottom_strip(c, table_x, strip_bot, table_w, min(cur_y - 14, 240), profile)
    if lab_comment:
        _draw_compact_note(c, lab_comment, table_x, 116, width - 40)


def draw_semen_analysis(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available):
    profile = REPORT_INFOGRAPHICS["SEMEN_ANALYSIS"]
    y = draw_analysis_title_box(c, ANALYSIS_DISPLAY_NAMES["SEMEN_ANALYSIS"], y, width, ANALYSIS_SUBTITLES["SEMEN_ANALYSIS"])
    top_y = y - 2

    results_dict = {}
    for r in results:
        if (r[4] if len(r) > 4 else 'template') != 'custom':
            unit = r[2] if len(r) > 2 and r[2] else ""
            results_dict[r[0]] = f"{r[1]} {unit}".strip()

    tf_names = [f[0] for f in template_fields]
    basic_keys = tf_names[:9]
    motility_keys = tf_names[9:13]
    morph_key = tf_names[13] if len(tf_names) > 13 else "sperm_morphology"

    tx, w1, w2 = 20, 165, 235
    table_w = w1 + w2
    side_x = tx + table_w + 9
    side_w = (width - 20) - side_x

    cur_y = _draw_table_header(c, tx, top_y, [("Parameter", w1, "left"), ("Result", w2, "center")], height=21)
    start_y, row_h = cur_y, 17.5
    for i, k in enumerate(basic_keys):
        rb = cur_y - row_h
        c.setFillColor(ZEBRA if i % 2 == 1 else WHITE)
        c.rect(tx, rb, table_w, row_h, stroke=0, fill=1)
        c.setStrokeColor(GRID)
        c.line(tx, rb, tx + table_w, rb)
        c.line(tx + w1, rb, tx + w1, cur_y)
        _draw_fitted_string(c, _normalize_display_label(k), tx + 8, rb + 5.2, w1 - 12, _FONTS["bold"], 8.5)
        _draw_fitted_string(c, results_dict.get(k, ""), tx + w1 + w2 / 2, rb + 5.2, w2 - 12, _FONTS["regular"], 8.7, "center")
        cur_y = rb
    c.setStrokeColor(BORDER)
    c.rect(tx, cur_y, table_w, start_y - cur_y, stroke=1, fill=0)
    cur_y -= 9

    cur_y = _draw_table_header(c, tx, cur_y, [("Motility", 78, "center"), ("Description", 232, "left"), ("Result", 90, "center")], height=19)
    descs = ['Rapid progressive movement', 'Slow progressive movement', 'Non-progressive movement', 'Immotile']
    m_start = cur_y
    for i, k in enumerate(motility_keys):
        rb = cur_y - 16.5
        c.setFillColor(ZEBRA if i % 2 == 1 else WHITE)
        c.rect(tx, rb, table_w, 16.5, stroke=0, fill=1)
        c.setStrokeColor(GRID)
        c.line(tx, rb, tx + table_w, rb)
        c.line(tx + 78, rb, tx + 78, cur_y)
        c.line(tx + 310, rb, tx + 310, cur_y)
        _draw_fitted_string(c, _normalize_display_label(k), tx + 39, rb + 4.8, 70, _FONTS["bold"], 8.2, "center")
        _draw_fitted_string(c, descs[i] if i < len(descs) else "", tx + 84, rb + 4.8, 220, _FONTS["regular"], 8.0)
        _draw_fitted_string(c, results_dict.get(k, ""), tx + 355, rb + 4.8, 82, _FONTS["bold"], 8.5, "center")
        cur_y = rb
    c.setStrokeColor(BORDER)
    c.rect(tx, cur_y, table_w, m_start - cur_y, stroke=1, fill=0)
    cur_y -= 8

    morph_val = results_dict.get(morph_key, "")
    c.setFillColor(ICE)
    c.setStrokeColor(BORDER)
    c.rect(tx, cur_y - 30, table_w, 30, stroke=1, fill=1)
    c.line(tx + w1, cur_y - 30, tx + w1, cur_y)
    _draw_fitted_string(c, _normalize_display_label(morph_key), tx + 8, cur_y - 18, w1 - 12, _FONTS["bold"], 8.5)
    _draw_fitted_string(c, morph_val, tx + w1 + w2 / 2, cur_y - 18, w2 - 12, _FONTS["regular"], 8.5, "center")
    cur_y -= 36

    has_vol = bool(results_dict.get("volume"))
    has_cnt = bool(results_dict.get("sperm_count"))
    has_mot = any(results_dict.get(k) for k in motility_keys)
    summary_items = [
        ("Volume & pH", "normal" if has_vol else None, "Recorded" if has_vol else "Pending"),
        ("Sperm Count", "normal" if has_cnt else None, "Recorded" if has_cnt else "Pending"),
        ("Motility Grading", "normal" if has_mot else None, "Recorded" if has_mot else "Pending"),
        ("Morphology", "normal" if morph_val else None, "Recorded" if morph_val else "Pending"),
    ]
    any_data = has_vol or has_cnt or has_mot or bool(morph_val)
    strip_bot = 136 if lab_comment else 118
    _draw_report_sidebar(
        c, side_x, top_y, side_w, strip_bot, profile, summary_items,
        "normal" if any_data else None,
        "Overall: Review semen parameters with your specialist." if any_data else "Overall: Enter semen values to summarize."
    )
    _draw_bottom_strip(c, tx, strip_bot, table_w, min(cur_y - 8, 236), profile)
    if lab_comment:
        _draw_compact_note(c, lab_comment, tx, 116, width - 40)


def draw_stool_analysis(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available):
    profile = REPORT_INFOGRAPHICS["STOOL_ANALYSIS"]
    y = draw_analysis_title_box(c, ANALYSIS_DISPLAY_NAMES["STOOL_ANALYSIS"], y, width, ANALYSIS_SUBTITLES["STOOL_ANALYSIS"])
    top_y = y - 2

    results_dict = {}
    for r in results:
        if (r[4] if len(r) > 4 else 'template') != 'custom':
            unit = r[2] if len(r) > 2 and r[2] else ""
            results_dict[r[0]] = f"{r[1]} {unit}".strip()

    tf_names = [f[0] for f in template_fields]
    basic_keys = tf_names[:6]
    parasites_key = tf_names[6] if len(tf_names) > 6 else "parasites"

    tx, w1, w2 = 20, 175, 225
    table_w = w1 + w2
    side_x = tx + table_w + 9
    side_w = (width - 20) - side_x

    cur_y = _draw_table_header(c, tx, top_y, [("Test", w1, "left"), ("Result", w2, "center")], height=23)
    start_y, row_h = cur_y, 26
    for i, k in enumerate(basic_keys):
        rb = cur_y - row_h
        c.setFillColor(ZEBRA if i % 2 == 1 else WHITE)
        c.rect(tx, rb, table_w, row_h, stroke=0, fill=1)
        c.setStrokeColor(GRID)
        c.line(tx, rb, tx + table_w, rb)
        c.line(tx + w1, rb, tx + w1, cur_y)
        _draw_fitted_string(c, _normalize_display_label(k), tx + 10, rb + 9, w1 - 16, _FONTS["bold"], 9.2)
        _draw_fitted_string(c, results_dict.get(k, ""), tx + w1 + w2 / 2, rb + 9, w2 - 14, _FONTS["regular"], 9.2, "center")
        cur_y = rb
    c.setStrokeColor(BORDER)
    c.rect(tx, cur_y, table_w, start_y - cur_y, stroke=1, fill=0)
    cur_y -= 10

    ph = 58
    c.setFillColor(ICE)
    c.setStrokeColor(BORDER)
    c.rect(tx, cur_y - ph, table_w, ph, stroke=1, fill=1)
    c.line(tx + w1, cur_y - ph, tx + w1, cur_y)
    _draw_fitted_string(c, _normalize_display_label(parasites_key), tx + 10, cur_y - ph / 2 - 3, w1 - 16, _FONTS["bold"], 9.2)
    _draw_fitted_string(c, results_dict.get(parasites_key, ""), tx + w1 + w2 / 2, cur_y - ph / 2 - 3, w2 - 14, _FONTS["regular"], 9.2, "center")
    cur_y -= ph + 12

    pval = results_dict.get(parasites_key, "").lower()
    p_abn = any(w in pval for w in ("pos", "present", "seen", "cyst", "ova", "troph"))
    summary_items = [
        ("Physical Check", "normal" if (results_dict.get("color") or results_dict.get("consistency")) else None, "Recorded" if (results_dict.get("color") or results_dict.get("consistency")) else "Pending"),
        ("WBC / RBC Cells", "normal" if (results_dict.get("wbcs") or results_dict.get("rbcs")) else None, "Checked" if (results_dict.get("wbcs") or results_dict.get("rbcs")) else "Pending"),
        ("Parasite Screen", "alert" if p_abn else ("normal" if pval else None), "Detected" if p_abn else ("None Seen" if pval else "Pending")),
    ]
    strip_bot = 136 if lab_comment else 118
    _draw_report_sidebar(
        c, side_x, top_y, side_w, strip_bot, profile, summary_items,
        "alert" if p_abn else ("normal" if any(results_dict.values()) else None),
        "Overall: Parasite findings require doctor review." if p_abn else ("Overall: Routine stool exam recorded." if any(results_dict.values()) else "Overall: Enter stool results.")
    )
    _draw_bottom_strip(c, tx, strip_bot, table_w, min(cur_y - 10, 240), profile)
    if lab_comment:
        _draw_compact_note(c, lab_comment, tx, 116, width - 40)


def draw_microbiology(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available):
    profile = REPORT_INFOGRAPHICS["MICROBIOLOGY"]
    y = draw_analysis_title_box(c, ANALYSIS_DISPLAY_NAMES["MICROBIOLOGY"], y, width, ANALYSIS_SUBTITLES["MICROBIOLOGY"])
    top_y = y - 2

    fixed_keys = ["specimen", "count", "gram_stain", "organism"]
    fixed_labels = {
        "specimen": "Specimen",
        "count": "Colony Count",
        "gram_stain": "Gram Stain",
        "organism": "Organism",
    }
    fixed_map, ab_fields = {}, []
    for r in results:
        kn = re.sub(r"[\s/()-]+", "_", str(r[0] or "").lower()).strip("_")
        if kn in fixed_keys:
            fixed_map[kn] = str(r[1] or "").strip()
        elif r[1]:
            ab_fields.append((r[0], str(r[1]).strip()))

    tx = 20
    table_w = 400
    gap = 10
    card_w = (table_w - gap) / 2.0  # 195pt each
    lx, rx = tx, tx + card_w + gap
    side_x = tx + table_w + 9
    side_w = (width - 20) - side_x

    org = fixed_map.get("organism", "")
    neg_culture = "negative" in org.lower()

    # --- 1. Modern rounded 2x2 Specimen Summary Cards ---
    cur_y = top_y
    card_h = 24
    for row_idx in range(2):
        rb = cur_y - card_h
        for col_idx, cx in enumerate([lx, rx]):
            k = fixed_keys[row_idx * 2 + col_idx]
            val = fixed_map.get(k, "") or "—"
            lbl = fixed_labels[k]
            lw_c = 68
            c.saveState()
            c.setFillColor(WHITE)
            c.setStrokeColor(BORDER)
            c.setLineWidth(0.85)
            c.roundRect(cx, rb, card_w, card_h, 5, stroke=1, fill=1)
            c.setFillColor(ICE)
            c.roundRect(cx, rb, lw_c, card_h, 5, stroke=0, fill=1)
            c.rect(cx + lw_c - 6, rb, 6, card_h, stroke=0, fill=1)
            c.setStrokeColor(GRID)
            c.line(cx + lw_c, rb, cx + lw_c, cur_y)
            c.restoreState()

            _draw_fitted_string(c, lbl, cx + 6, rb + 8.5, lw_c - 10, _FONTS["bold"], 7.9, color=NAVY)
            val_col = TEXT_DARK
            if k == "organism" and val != "—":
                val_col = GREEN if neg_culture else RED
            elif k == "gram_stain" and val != "—":
                val_col = BLUE if "pos" in val.lower() else TEXT_MID
            _draw_fitted_string(
                c, val, cx + lw_c + (card_w - lw_c) / 2, rb + 8.5, card_w - lw_c - 8,
                _FONTS["bold"], 8.1, "center", val_col
            )
        cur_y = rb - 5
    cur_y -= 2

    n_sens = sum(1 for _, v in ab_fields if "sens" in v.lower())
    n_int = sum(1 for _, v in ab_fields if "int" in v.lower())
    n_res = sum(1 for _, v in ab_fields if "res" in v.lower())

    # --- 2. Sensitivity Count Summary Pill Strip ---
    pill_h = 19
    pill_y = cur_y - pill_h
    pills = [
        (f"Sensitive: {n_sens}", GREEN_BG, GREEN, GREEN),
        (f"Intermediate: {n_int}", colors.HexColor("#FFFBEB"), AMBER, colors.HexColor("#B45309")),
        (f"Resistant: {n_res}", RED_BG, RED, RED),
        (f"Tested: {len(ab_fields)}", ICE, BORDER, NAVY),
    ]
    pw = (table_w - 15) / 4.0
    for idx, (ptxt, pbg, pbd, pcol) in enumerate(pills):
        px = tx + idx * (pw + 5)
        c.saveState()
        c.setFillColor(pbg)
        c.setStrokeColor(pbd)
        c.setLineWidth(0.8)
        c.roundRect(px, pill_y, pw, pill_h, 9.5, stroke=1, fill=1)
        c.restoreState()
        _draw_fitted_string(c, ptxt, px + pw / 2, pill_y + 6.2, pw - 8, _FONTS["bold"], 7.7, "center", pcol)
    cur_y = pill_y - 7

    # --- 3. Antibiotic Sensitivity Table (with rounded color badges!) or Negative Culture Card ---
    lw, vw = 109, 86  # 195pt per half-table
    strip_bot = 136 if lab_comment else 118
    strip_top_max = 236 if len(ab_fields) > 22 else 240

    if ab_fields:
        cur_y = min(
            _draw_table_header(c, lx, cur_y, [("Antibiotic", lw, "left"), ("Sensitivity", vw, "center")], height=19),
            _draw_table_header(c, rx, cur_y, [("Antibiotic", lw, "left"), ("Sensitivity", vw, "center")], height=19),
        )
        half = (len(ab_fields) + 1) // 2
        avail_h = cur_y - (strip_top_max + 8)
        row_h = min(19.0, max(13.2, avail_h / max(1, half)))
        start_y = cur_y
        badge_h = max(9.8, row_h - 3.6)
        badge_w = vw - 14

        for i in range(half):
            rb = cur_y - row_h
            bg = ZEBRA if i % 2 == 1 else WHITE
            for cx, item_idx in [(lx, i), (rx, i + half)]:
                c.saveState()
                c.setFillColor(bg)
                c.rect(cx, rb, card_w, row_h, stroke=0, fill=1)
                c.setStrokeColor(GRID)
                c.setLineWidth(0.45)
                c.line(cx, rb, cx + card_w, rb)
                c.line(cx + lw, rb, cx + lw, cur_y)
                c.restoreState()

                if item_idx < len(ab_fields):
                    aname, aval = ab_fields[item_idx]
                    al = aval.lower()
                    if "sens" in al:
                        b_bg, b_bd, b_txt = GREEN_BG, GREEN, GREEN
                    elif "res" in al:
                        b_bg, b_bd, b_txt = RED_BG, RED, RED
                    else:
                        b_bg, b_bd, b_txt = colors.HexColor("#FFFBEB"), AMBER, colors.HexColor("#B45309")

                    ty = rb + (row_h - 6.0) / 2 + 0.5
                    _draw_fitted_string(
                        c, _normalize_display_label(aname), cx + 6, ty, lw - 10,
                        _FONTS["bold"], 7.3 if row_h < 15.5 else 7.9, color=TEXT_DARK
                    )
                    # Rounded color-coded sensitivity badge
                    bx = cx + lw + (vw - badge_w) / 2
                    by = rb + (row_h - badge_h) / 2
                    c.saveState()
                    c.setFillColor(b_bg)
                    c.setStrokeColor(b_bd)
                    c.setLineWidth(0.55)
                    c.roundRect(bx, by, badge_w, badge_h, badge_h / 2, stroke=1, fill=1)
                    c.restoreState()
                    _draw_fitted_string(
                        c, aval, cx + lw + vw / 2, by + (badge_h - 5.8) / 2 + 0.5, badge_w - 6,
                        _FONTS["bold"], 6.8 if row_h < 15.5 else 7.4, "center", b_txt
                    )
            cur_y = rb

        c.saveState()
        c.setStrokeColor(BORDER)
        c.setLineWidth(0.9)
        c.rect(lx, cur_y, card_w, start_y - cur_y, stroke=1, fill=0)
        c.rect(rx, cur_y, card_w, start_y - cur_y, stroke=1, fill=0)
        c.restoreState()
    elif neg_culture:
        box_h = 110
        by = cur_y - box_h - 8
        c.saveState()
        c.setFillColor(GREEN_BG)
        c.setStrokeColor(GREEN)
        c.setLineWidth(1.1)
        c.roundRect(tx, by, table_w, box_h, 8, stroke=1, fill=1)
        c.restoreState()
        _draw_status_circle(c, tx + table_w / 2, by + box_h - 28, radius=13, status="normal")
        _draw_fitted_string(c, "No Bacterial Growth Detected", tx + table_w / 2, by + 50, table_w - 30, _FONTS["bold"], 12.0, "center", GREEN)
        _draw_fitted_string(
            c, "Incubated for 48 hours — no pathogenic bacteria isolated. Antibiotic susceptibility panel not required.",
            tx + table_w / 2, by + 30, table_w - 28, _FONTS["regular"], 8.0, "center", TEXT_MID
        )
        cur_y = by - 6
    else:
        box_h = 68
        by = cur_y - box_h - 6
        c.saveState()
        c.setFillColor(ICE)
        c.setStrokeColor(BORDER)
        c.roundRect(tx, by, table_w, box_h, 8, stroke=1, fill=1)
        c.restoreState()
        _draw_fitted_string(
            c, "No antibiotic sensitivity results recorded.",
            tx + table_w / 2, by + box_h / 2 - 3, table_w - 24, _FONTS["italic"], 8.8, "center", TEXT_MID
        )
        cur_y = by - 6

    summary_items = [
        ("Organism", "normal" if neg_culture else ("high" if org else None), "No Growth" if neg_culture else ("Detected" if org else "Pending")),
        ("Sensitive Drugs", "normal" if n_sens else None, f"{n_sens} tested" if n_sens else "None"),
        ("Intermediate", "low" if n_int else None, f"{n_int} tested" if n_int else "None"),
        ("Resistant Drugs", "high" if n_res else None, f"{n_res} tested" if n_res else "None"),
    ]
    ov_st = "normal" if neg_culture else ("alert" if (org or n_res) else None)
    ov_txt = (
        "Overall: No bacterial growth detected." if neg_culture
        else ("Overall: Share antibiotic panel with your doctor." if (org or ab_fields)
              else "Overall: Enter culture results to evaluate.")
    )

    _draw_report_sidebar(c, side_x, top_y, side_w, strip_bot, profile, summary_items, ov_st, ov_txt)
    _draw_bottom_strip(c, tx, strip_bot, table_w, min(cur_y - 8, strip_top_max), profile)
    if lab_comment:
        _draw_compact_note(c, lab_comment, tx, 116, width - 40)


def draw_lap_report(c, results, y, width, height, footer_height, arabic_available):
    profile = REPORT_INFOGRAPHICS["LAP_REPORT"]
    results_dict = {r[0]: r[1] for r in results}
    title_val = results_dict.get("title", "") or "LABORATORY REPORT"
    y = draw_analysis_title_box(c, title_val, y, width, ANALYSIS_SUBTITLES["LAP_REPORT"])
    top_y = y - 2

    tx, table_w = 20, 400
    side_x = tx + table_w + 9
    side_w = (width - 20) - side_x

    content_val = results_dict.get("content", "")
    is_rtl = _has_rtl(content_val)
    lines = _wrap_text(_fmt_text(content_val), _FONTS["regular"], 9.5, table_w - 24) if content_val else []
    content_h = 310

    c.saveState()
    c.setFillColor(WHITE)
    c.setStrokeColor(BORDER)
    c.setLineWidth(1.0)
    c.roundRect(tx, top_y - content_h, table_w, content_h, 8, stroke=1, fill=1)
    c.restoreState()

    ty = top_y - 20
    c.setFillColor(TEXT_DARK)
    c.setFont(_FONTS["regular"], 9.5)
    for line in lines:
        if ty < top_y - content_h + 14:
            break
        if is_rtl:
            c.drawRightString(tx + table_w - 12, ty, line)
        else:
            c.drawString(tx + 12, ty, line)
        ty -= 14

    summary_items = [
        ("Report Title", "normal" if results_dict.get("title") else None, "Provided" if results_dict.get("title") else "Pending"),
        ("Clinical Findings", "normal" if content_val else None, "Documented" if content_val else "Pending"),
        ("Physician Review", "normal" if content_val else None, "Recommended"),
    ]
    _draw_report_sidebar(
        c, side_x, top_y, side_w, 118, profile, summary_items,
        "normal" if content_val else None,
        "Overall: Review full clinical narrative with your physician." if content_val else "Overall: No clinical text recorded yet."
    )
    _draw_bottom_strip(c, tx, 118, table_w, 240, profile)


# =======================================
# Main PDF Generation Functions
# =======================================

def generate_pdf(analysis_id):
    """Generate PDF for a single analysis (thread-safe via per-analysis lock)."""
    with get_pdf_lock(f"analysis:{analysis_id}"):
        return _generate_pdf_impl(analysis_id)


def _generate_pdf_impl(analysis_id):
    arabic_available = setup_fonts()

    conn = getdb()
    cur = conn.cursor()
    cur.execute("""
        SELECT p.patient_name, p.patient_id_number, p.phone, p.age, p.gender,
               p.doctor_name, a.analysis_type, a.created_at,
               COALESCE(a.custom_name, a.analysis_type) as analysis_display_name,
               COALESCE(a.sample_date, a.created_at) as sample_date,
               a.share_token, a.cloud_url
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.id = ?
    """, (analysis_id,))
    analysis = cur.fetchone()
    if not analysis:
        conn.close()
        return None

    cur.execute("""
        SELECT field_name, field_value, unit, normal_range, field_type
        FROM results WHERE analysis_id = ? ORDER BY id
    """, (analysis_id,))
    results = cur.fetchall()

    cur.execute("SELECT comment FROM lab_comments WHERE analysis_id = ?", (analysis_id,))
    comment_row = cur.fetchone()
    lab_comment = comment_row[0] if comment_row else ""

    analysis_type = analysis[6]
    template_fields = []
    if analysis_type in SHOW_ALL_FIELDS:
        cur.execute("SELECT fields FROM analysis_templates WHERE analysis_name = ?", (analysis_type,))
        tr = cur.fetchone()
        if tr:
            template_fields = [(f['name'], f.get('unit', ''), f.get('normal_range', '')) for f in json.loads(tr[0])]
    conn.close()

    settings = load_lab_settings()
    share_token = analysis[10] or generate_share_token()
    lab_no = _make_lab_no(analysis_type, analysis[9], analysis_id)
    report_date_str = _safe_date_display(analysis[7], include_time=True)
    test_label = ANALYSIS_DISPLAY_NAMES.get(analysis_type, analysis[8])
    status_text = _quick_report_status(analysis_type, results)
    verify_code = compute_verify_code(lab_no, analysis[0], test_label, report_date_str, status_text)
    offline_payload = build_offline_qr_payload(
        settings.get("lab_name_en") or LAB_NAME_EN,
        lab_no, analysis[0], test_label, report_date_str, status_text, verify_code
    )

    now = datetime.now()
    folder_path = os.path.join(PDF_OUTPUT_DIR, now.strftime("%Y"), now.strftime("%m"))
    os.makedirs(folder_path, exist_ok=True)
    patient_name = re.sub(r'[\\/:*?"<>|]', '', analysis[0].replace(" ", "_"))
    pdf_path = os.path.join(folder_path, f"{patient_name}_{analysis_id}.pdf")
    patient_data = (analysis[0], analysis[1], analysis[2], analysis[3], analysis[4], analysis[5], analysis[9])

    def _render_single(qr_payload, is_cloud):
        qr_footer = {
            "qr_payload": qr_payload,
            "is_cloud": is_cloud,
            "lab_no": lab_no,
            "verify_code": verify_code,
            "settings": settings,
        }
        c = canvas.Canvas(pdf_path, pagesize=A4)
        width, height = A4
        header_height, footer_height = draw_header_footer(c, width, height, arabic_available)
        y = height - header_height - 10
        y = draw_patient_info_boxes(c, patient_data, y, width, arabic_available, analysis_type, analysis_id, analysis[7])

        if analysis_type == 'HEMATOLOGY':
            draw_cbc_report(c, results, lab_comment, y, width, height, footer_height, arabic_available)
        elif analysis_type == 'URINE_ANALYSIS':
            draw_urine_analysis(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available)
        elif analysis_type == 'SEMEN_ANALYSIS':
            draw_semen_analysis(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available)
        elif analysis_type == 'STOOL_ANALYSIS':
            draw_stool_analysis(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available)
        elif analysis_type == 'MICROBIOLOGY':
            draw_microbiology(c, results, template_fields, lab_comment, y, width, height, footer_height, arabic_available)
        elif analysis_type == 'LAP_REPORT':
            draw_lap_report(c, results, y, width, height, footer_height, arabic_available)
        else:
            subtitle = ANALYSIS_SUBTITLES.get(analysis_type, "LABORATORY REPORT")
            draw_general_analysis(
                c, test_label, results, lab_comment, y, width, height, footer_height,
                arabic_available, patient_data=patient_data, subtitle=subtitle,
                analysis_type=analysis_type, analysis_id=analysis_id, custom_name=analysis[8],
                qr_footer=qr_footer
            )

        # Draw QR + Signature bar on page 1 (for multi-page general overflow, page 1 also gets it if we check getPageNumber)
        if c.getPageNumber() == 1:
            draw_date_signature_boxes(c, 59, width, **qr_footer)
        c.save()

    saved_cloud_url = None
    planned_cloud_url = get_public_cloud_url(share_token, settings) if settings.get("qr_enabled", True) else None
    if planned_cloud_url:
        _render_single(planned_cloud_url, is_cloud=True)
        ok, res = upload_pdf_to_cloud(pdf_path, share_token, settings)
        if ok:
            saved_cloud_url = res
        else:
            print(f"   ⚠️ Cloud upload failed for analysis {analysis_id} ({res}); falling back to offline QR.")
            _render_single(offline_payload, is_cloud=False)
    else:
        _render_single(offline_payload, is_cloud=False)

    conn = getdb()
    cur = conn.cursor()
    cur.execute(
        "UPDATE analysis_instances SET pdf_path = ?, share_token = ?, cloud_url = ? WHERE id = ?",
        (pdf_path, share_token, saved_cloud_url, analysis_id)
    )
    conn.commit()
    conn.close()
    return pdf_path


def generate_comprehensive_pdf(patient_id):
    """Generate comprehensive PDF combining all standard patient analyses (thread-safe)."""
    with get_pdf_lock(f"comp:{patient_id}"):
        return _generate_comprehensive_pdf_impl(patient_id)


def _generate_comprehensive_pdf_impl(patient_id):
    arabic_available = setup_fonts()

    conn = getdb()
    cur = conn.cursor()
    cur.execute("""
        SELECT patient_name, patient_id_number, phone, age, gender, doctor_name, created_at,
               comp_share_token, comp_cloud_url
        FROM patients WHERE id = ?
    """, (patient_id,))
    patient = cur.fetchone()
    if not patient:
        conn.close()
        return None

    cur.execute("""
        SELECT id, analysis_type, COALESCE(custom_name, analysis_type) as analysis_display_name,
               COALESCE(sample_date, created_at) as sample_date
        FROM analysis_instances
        WHERE patient_id = ? ORDER BY created_at, id
    """, (patient_id,))
    analyses = [a for a in cur.fetchall() if a[1] not in STANDALONE_ANALYSES]
    if not analyses:
        conn.close()
        return None

    # Preload panel results & comments so layout pagination can avoid orphan splits
    panels = []
    all_results = []
    all_comments = []
    for analysis_id, analysis_type, custom_disp, _ in analyses:
        display_name = ANALYSIS_DISPLAY_NAMES.get(analysis_type, custom_disp)
        subtitle = ANALYSIS_SUBTITLES.get(analysis_type)
        cur.execute("SELECT field_name, field_value, unit, normal_range, field_type FROM results WHERE analysis_id = ? ORDER BY id", (analysis_id,))
        res_rows = cur.fetchall()
        cur.execute("SELECT comment FROM lab_comments WHERE analysis_id = ?", (analysis_id,))
        crow = cur.fetchone()
        if crow and crow[0]:
            all_comments.append(crow[0])
        panels.append((display_name, subtitle, res_rows))
        all_results.extend(res_rows)
    conn.close()

    settings = load_lab_settings()
    share_token = patient[7] or generate_share_token()
    now = datetime.now()
    sample_dt = analyses[0][3] or patient[6]
    lab_no = _make_lab_no("GENERAL", sample_dt, None)
    report_date_str = _safe_date_display(now.strftime("%Y-%m-%d %I:%M %p"), include_time=True)
    status_text = _quick_report_status("GENERAL", all_results)
    verify_code = compute_verify_code(lab_no, patient[0], "Comprehensive Report", report_date_str, status_text)
    offline_payload = build_offline_qr_payload(
        settings.get("lab_name_en") or LAB_NAME_EN,
        lab_no, patient[0], f"Comprehensive ({len(panels)} panels)", report_date_str, status_text, verify_code
    )

    folder_path = os.path.join(PDF_OUTPUT_DIR, now.strftime("%Y"), now.strftime("%m"))
    os.makedirs(folder_path, exist_ok=True)
    patient_name = re.sub(r'[\\/:*?"<>|]', '', patient[0].replace(" ", "_"))
    pdf_path = os.path.join(folder_path, f"{patient_name}_comprehensive_{patient_id}.pdf")
    patient_data = (patient[0], patient[1], patient[2], patient[3], patient[4], patient[5], sample_dt)

    def _render_comp(qr_payload, is_cloud):
        qr_footer = {
            "qr_payload": qr_payload,
            "is_cloud": is_cloud,
            "lab_no": lab_no,
            "verify_code": verify_code,
            "settings": settings,
        }
        c = canvas.Canvas(pdf_path, pagesize=A4)
        width, height = A4
        header_height, footer_height = draw_header_footer(c, width, height, arabic_available)
        y = height - header_height - 10
        y = draw_patient_info_boxes(c, patient_data, y, width, arabic_available, "GENERAL", None, now.strftime("%Y-%m-%d %I:%M %p"))

        tx, col_widths = 20, [215, 110, 95, width - 40 - 420]
        total_w = sum(col_widths)
        specs = [("Parameter", col_widths[0], "left"), ("Result", col_widths[1], "center"),
                 ("Unit", col_widths[2], "center"), ("Reference Range", col_widths[3], "center")]
        row_h = 18.5
        content_floor = 122  # Leaves clean room for the QR + Signature bar (y=61..113)

        for display_name, subtitle, results in panels:
            header_est = 62 if subtitle else 49
            keep_together = len(results) <= 10
            needed = header_est + (len(results) * row_h if keep_together else min(len(results), 5) * row_h)
            # Jump to next page if small panel would split awkwardly (unless already at top of page)
            if y - needed < content_floor and y < height - header_height - 100:
                draw_date_signature_boxes(c, 59, width, **qr_footer)
                c.showPage()
                header_height, footer_height = draw_header_footer(c, width, height, arabic_available)
                y = height - header_height - 10
                y = draw_patient_info_boxes(c, patient_data, y, width, arabic_available, "GENERAL", None)

            y = draw_analysis_title_box(c, display_name, y, width, subtitle)
            y = _draw_table_header(c, tx, y, specs, height=20)
            table_start_y = y

            for idx, r in enumerate(results):
                if y - row_h < content_floor:
                    c.setStrokeColor(BORDER)
                    c.rect(tx, y, total_w, table_start_y - y, stroke=1, fill=0)
                    draw_date_signature_boxes(c, 59, width, **qr_footer)
                    c.showPage()
                    header_height, footer_height = draw_header_footer(c, width, height, arabic_available)
                    y = height - header_height - 10
                    y = draw_patient_info_boxes(c, patient_data, y, width, arabic_available, "GENERAL", None)
                    y = draw_analysis_title_box(c, f"{display_name} (CONTINUED)", y, width, subtitle)
                    y = _draw_table_header(c, tx, y, specs, height=20)
                    table_start_y = y

                val = str(r[1] or "")
                rng = r[3] if len(r) > 3 and r[3] else ""
                st = _eval_range_status(val, rng)
                disp_val = f"{val} H" if st == "high" else (f"{val} L" if st == "low" else val)
                rb = y - row_h
                c.setFillColor(ZEBRA if idx % 2 == 1 else WHITE)
                c.rect(tx, rb, total_w, row_h, stroke=0, fill=1)
                c.setStrokeColor(GRID)
                c.line(tx, rb, tx + total_w, rb)
                vx = tx
                for cw in col_widths[:-1]:
                    vx += cw
                    c.line(vx, rb, vx, y)
                _draw_fitted_string(c, _normalize_display_label(r[0]), tx + 10, rb + 5.5, col_widths[0] - 16, _FONTS["bold"], 8.8)
                _draw_fitted_string(c, disp_val, tx + col_widths[0] + col_widths[1] / 2, rb + 5.5, col_widths[1] - 10, _FONTS["bold"], 9.0, "center", RED if st == "high" else (BLUE if st == "low" else TEXT_DARK))
                _draw_fitted_string(c, r[2] if len(r) > 2 and r[2] else "", tx + col_widths[0] + col_widths[1] + col_widths[2] / 2, rb + 5.5, col_widths[2] - 10, _FONTS["regular"], 8.6, "center", TEXT_MID)
                _draw_fitted_string(c, rng, tx + col_widths[0] + col_widths[1] + col_widths[2] + col_widths[3] / 2, rb + 5.5, col_widths[3] - 10, _FONTS["regular"], 8.6, "center", TEXT_MID)
                y = rb

            c.setStrokeColor(BORDER)
            c.rect(tx, y, total_w, table_start_y - y, stroke=1, fill=0)
            y -= 12

        # Fit educational strip only when it fits comfortably on the current page (no lonely trailing page!)
        strip_bot = 138 if all_comments else 120
        avail_strip_h = (y - 6) - strip_bot
        if avail_strip_h >= 96:
            strip_top = min(y - 6, strip_bot + 132)
            _draw_bottom_strip(c, 20, strip_bot, width - 40, strip_top, REPORT_INFOGRAPHICS["GENERAL"])
        if all_comments:
            _draw_compact_note(c, " | ".join(all_comments), 20, 117, width - 40)
        draw_date_signature_boxes(c, 59, width, **qr_footer)
        c.save()

    saved_cloud_url = None
    planned_cloud_url = get_public_cloud_url(share_token, settings) if settings.get("qr_enabled", True) else None
    if planned_cloud_url:
        _render_comp(planned_cloud_url, is_cloud=True)
        ok, res = upload_pdf_to_cloud(pdf_path, share_token, settings)
        if ok:
            saved_cloud_url = res
        else:
            print(f"   ⚠️ Cloud upload failed for comprehensive PDF patient {patient_id} ({res}); falling back to offline QR.")
            _render_comp(offline_payload, is_cloud=False)
    else:
        _render_comp(offline_payload, is_cloud=False)

    conn = getdb()
    cur = conn.cursor()
    cur.execute(
        "UPDATE patients SET comp_share_token = ?, comp_cloud_url = ? WHERE id = ?",
        (share_token, saved_cloud_url, patient_id)
    )
    conn.commit()
    conn.close()
    return pdf_path
