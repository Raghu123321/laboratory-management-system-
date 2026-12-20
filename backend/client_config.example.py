# client_config.example.py
# Copy this file, rename it to client_config.py, and fill in the details

LAB_NAME_EN = "Laboratory System"
LAB_NAME_AR = ""
LAB_SUBTITLE = "Diagnostics & Labs"
LAB_TAGLINE = "Your Health, Our Priority"
LAB_FOOTER_TAGLINE = "Stay Healthy... Stay Happy..."
LAB_PHONE = ""
LAB_EMAIL = ""
LAB_ADDRESS = ""
LAB_LICENSE = ""
LAB_LICENSE_EN = ""
PRIMARY_COLOR = "#0B3566"
APP_NAME = "Laboratory System"

# QR Code & Digital Signature defaults (can also be overridden in LapData/lab_settings.json)
QR_ENABLED = True
SHOW_SIGNATURE = True
SIGNATORY_NAME = ""          # e.g., "Dr. R. Sharma"
SIGNATORY_TITLE = ""         # e.g., "MD Pathology"
SIGNATURE_IMAGE_PATH = ""    # Optional: auto-detects LapData/signature.png or .jpg
STAMP_IMAGE_PATH = ""        # Optional: auto-detects LapData/stamp.png or .jpg

# Optional Cloud Storage for online PDF QR links ("none", "supabase", or "r2")
# Leave as "none" for 100% offline text-summary QR codes.
CLOUD_PROVIDER = "none"
SUPABASE_URL = ""            # e.g., "https://<project>.supabase.co"
SUPABASE_KEY = ""            # Supabase service_role or upload key
SUPABASE_BUCKET = "lab-reports"
R2_ENDPOINT_URL = ""         # Requires boto3 if CLOUD_PROVIDER = "r2"
R2_ACCESS_KEY_ID = ""
R2_SECRET_ACCESS_KEY = ""
R2_BUCKET = ""
R2_PUBLIC_BASE_URL = ""      # e.g., "https://reports.yourdomain.com"
