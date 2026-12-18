<div align="center">

# 🧪 Laboratory System

**A desktop-ready diagnostic laboratory system for patient tracking, customizable test panels, analytics, and publication-grade infographic PDF reports.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?style=for-the-badge&logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Local%20DB-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![ReportLab](https://img.shields.io/badge/ReportLab-Infographic%20PDF-0B2E59?style=for-the-badge)
![Windows](https://img.shields.io/badge/Windows-PyWebView%20%7C%20EXE-0078D6?style=for-the-badge&logo=windows&logoColor=white)

</div>

---

## Overview

This application streamlines day-to-day workflows for clinical and diagnostic laboratories. It runs locally as a **Windows desktop app** (via PyWebView) or directly in a **web browser**, stores all records privately in SQLite, and generates modern, patient-friendly **A4 infographic PDF reports**—no cloud dependency or external CDN required.

```mermaid
flowchart LR
    A["Desktop Launcher (launcher.py)"] --> B["Flask Server (app.py)"]
    B --> C["SQLite Database (LapData/lap.db)"]
    B --> D["Dynamic Web UI (Dark Theme)"]
    D --> E["PDF Engine (ReportLab + Custom Artwork)"]
    E --> F["A4 Infographic PDFs (LapData/pdf_reports/)"]
```

---

## Key Highlights

- **Infographic PDF Reports (Every Test Type)**
  - Cohesive navy & sky-blue wave header and curved ECG footer with custom lab branding.
  - Rounded patient info card with vector avatar & calendar icons, auto-generated Lab No., collection date, and reporting timestamp.
  - Zebra-striped result tables with automatic **`H` (High)**, **`L` (Low)**, **`Sensitive` / `Intermediate` / `Resistant`**, and qualitative status flagging.
  - Right-side educational panel on every report: **`About <Test>`**, **3 illustrated info cards**, and a dynamic **`What Your Report Shows?`** evaluation box with a color-coded **Overall** summary pill.
  - Bottom illustrated component strip (including the 5-cell **TLC & Its Components** differential strip on CBC reports).
  - Smart auto-matching for custom **`GENERAL`** reports based on report title keywords (e.g., *Liver*, *Kidney*, *Thyroid*, *CBC*, *Urine*).
  - Full Unicode font rendering (bundled Arial TTF family) plus RTL shaping support (`arabic-reshaper` & `python-bidi`) for multilingual patient/doctor names and comments.

- **Multi-Analysis Tabbed Entry**
  - Select multiple test panels at once in a clean tabbed interface that preserves entered values when adding or removing tabs.
  - Remove any selected panel directly via the tab **`✕`** button or checkbox.
  - Auto-fills dropdown normal ranges based on patient **age** (child vs. adult) and **gender**.
  - Supports custom ad-hoc rows on every panel, free-form narrative reports, and optional lab comments.

- **Patient Lookup, History & Report Management**
  - Live patient search bar in the header to link new visits to existing patient records without duplicating profiles.
  - Dedicated **Patient History** view showing every analysis across visits.
  - Searchable, month-filterable **Reports** table with **View**, **Edit & Regenerate PDF**, **History**, and **Delete** actions (automatically keeping Comprehensive PDFs in sync).

- **No-Code Template & Doctor Administration**
  - **Template Settings**: Rename fields, change units and reference ranges, switch inputs between **Text** and **Dropdown** (with custom option lists), add/remove fields, and **drag-and-drop reorder** rows.
  - **Manage Doctors**: Add referring doctors and soft-delete inactive entries without breaking historical records.

- **Monthly Analytics Dashboard**
  - Tracks distinct patients, total analyses performed, and a visual breakdown chart by test type for any selected month.

---

## Supported Diagnostic Panels (12 Built-In)

| Panel | Key Layout & Contents |
|---|---|
| **Hematology (CBC)** | Full 15-parameter panel (`Hb`, `RBC`, `Hct`, `MCV`, `MCH`, `MCHC`, `RDW-CV`, `WBC`, 5-part DLC, `Platelets`, `MPV`) + 5-cell TLC strip |
| **Clinical Chemistry** | Blood sugar, `HbA1c`, renal profile, electrolytes, lipids, and liver enzymes |
| **Hormones Panel** | Thyroid panel (`T3`, `T4`, `Free T3/T4`, `TSH`), reproductive hormones, and endocrine markers |
| **Tumor Markers** | `CEA`, `PSA`, `CA 15-3`, `CA-125`, `CA 19-9`, and alpha-fetoprotein |
| **Serology — Immunology** | Pregnancy test, `H. pylori`, `RF`, `CRP`, `ASOT`, `VDRL`, `Brucella`, `Widal`, and more |
| **Serology — Virology** | Hepatitis markers (`HBsAg`, `HCV`, etc.), `HIV`, `TORCH`, `EBV`, and `CMV` |
| **Urine Analysis** | 2-column physical/chemical & microscopic layout with automatic screening summary |
| **Semen Analysis** | Macroscopic values, 4-grade motility table (`A–D`), and wrapped morphology |
| **Stool Analysis** | Macroscopic/microscopic table plus dedicated parasites section |
| **Microbiology & Culture** | 2×2 specimen header + color-coded antibiotic sensitivity table (33 antibiotics) |
| **Laboratory Report** | Free-form titled narrative report with clinical guidance sidebar |
| **General (Custom)** | Define any report title and dynamic rows; auto-matches sidebar artwork by keyword |

*Any 2 or more standard (non-standalone) analyses for the same patient automatically produce a combined **Comprehensive PDF**.*

---

## Quick Start

### 1. Clone the repository

```powershell
git clone https://github.com/Raghu123321/laboratory-management-system-.git
cd laboratory-management-system-
```

### 2. Configure your laboratory branding

Copy the example config and edit it with your details (`client_config.py` is gitignored to keep your local settings private):

```powershell
Copy-Item client_config.example.py client_config.py
```

Available settings in `client_config.py`:

| Key | Purpose |
|---|---|
| `LAB_NAME_EN` / `LAB_NAME_AR` | Laboratory display name shown in the UI & PDF header |
| `LAB_SUBTITLE` | Secondary line under the logo (e.g., `Diagnostics & Labs`) |
| `LAB_TAGLINE` | Header slogan (e.g., `Your Health, Our Priority`) |
| `LAB_FOOTER_TAGLINE` | Centered footer message between ECG pulse lines |
| `LAB_PHONE`, `LAB_EMAIL`, `LAB_ADDRESS` | Contact block displayed in the PDF header |
| `LAB_LICENSE`, `LAB_LICENSE_EN` | Optional licensing label |
| `PRIMARY_COLOR` | Accent color hex code |

### 3. Install dependencies

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Run the app

- **Desktop window mode (PyWebView):**
  ```powershell
  python launcher.py
  ```
- **Browser mode (Flask directly):**
  ```powershell
  python app.py
  ```
  Then visit `http://127.0.0.1:5000/new-report`.

On first launch, `../LapData/` is created automatically beside the project folder to store `lap.db` and generated PDFs (`pdf_reports/YYYY/MM/`).

---

## Project Structure

```text
laboratory-management-system-/
├── app.py                     # Flask app factory, blueprints & initialization
├── config.py                  # Dev / PyInstaller path resolution
├── launcher.py                # Desktop entry point (free port + PyWebView)
├── client_config.example.py   # Template for local branding config
├── requirements.txt           # Python dependencies
├── LaboratorySystem.spec      # PyInstaller build specification
├── setup.iss                  # Inno Setup Windows installer script
├── models/
│   ├── database.py            # SQLite connection (foreign keys enabled)
│   └── schema.py              # Tables & startup migrations
├── routes/
│   ├── patients.py            # New report, search, view, edit, history & PDF open
│   ├── reports.py             # Reports list, month filter & delete
│   ├── doctors.py             # Add & soft-delete doctors
│   ├── settings.py            # Template editor & drag-and-drop field reordering
│   ├── stats.py               # Monthly patient/test statistics
│   └── print_routes.py        # Inline PDF & HTML print views
├── services/
│   ├── pdf_service.py         # Infographic PDF engine (all 12 panels + comprehensive)
│   ├── template_service.py    # Built-in panel definitions & safe CBC upgrade
│   └── seed_doctors.py        # Default doctor seeding
├── templates/                 # Jinja2 HTML views (dark slate-teal theme)
└── static/
    ├── css/                   # Theme & per-page stylesheets
    ├── fonts/                 # Bundled Arial & IBM Plex Sans TTF fonts
    ├── js/                    # Drawer navigation & SortableJS
    └── img/
        ├── header.png         # Generic header image fallback
        ├── Logo.png           # App logo
        ├── WaterMark.png      # App header & screensaver logo
        └── report_assets/     # Header banner, logo & 24 medical card/cell illustrations
```

---

## Packaging as a Windows Installer (Optional)

```powershell
# 1. Build standalone executable
pyinstaller LaboratorySystem.spec

# 2. Compile installer
# Update paths in setup.iss to match your machine, then compile with Inno Setup
```

---

## Tech Stack

- **Backend:** Python 3.10+, Flask 3.1, SQLite3
- **PDF & Typography:** ReportLab 4, Pillow, bundled TrueType fonts, `arabic-reshaper`, `python-bidi`
- **Frontend:** HTML5, CSS3 (Slate Blue-Teal dark theme), Vanilla JS, SortableJS (fully offline)
- **Desktop Packaging:** PyWebView, PyInstaller, Inno Setup

---

## License

Proprietary — All rights reserved.
