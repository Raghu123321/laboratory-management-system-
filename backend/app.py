#########################
# Main application file #
#########################

import sys
from flask import Flask, jsonify, redirect
from config import DATA_DIR, TEMPLATE_DIR, STATIC_DIR
from env_config import (
    LAB_NAME_EN, LAB_NAME_AR, LAB_PHONE,
    LAB_ADDRESS, LAB_LICENSE, PRIMARY_COLOR, SECRET_KEY
)
import os

# Import routes
from routes.patients import patients_bp
from routes.reports import reports_bp
from routes.doctors import doctors_bp  
from routes.settings import settings_bp
from routes.stats import stats_bp
from routes.print_routes import print_bp

app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
if SECRET_KEY:
    app.secret_key = SECRET_KEY

# Register Blueprints
app.register_blueprint(patients_bp)
app.register_blueprint(reports_bp)
app.register_blueprint(doctors_bp)
app.register_blueprint(settings_bp)
app.register_blueprint(stats_bp)
app.register_blueprint(print_bp)

@app.context_processor
def inject_lab_info():
    return dict(
        lab_name_en=LAB_NAME_EN,
        lab_name_ar=LAB_NAME_AR,
        lab_phone=LAB_PHONE,
        lab_address=LAB_ADDRESS,
        lab_license=LAB_LICENSE,
        primary_color=PRIMARY_COLOR,
    )

@app.route("/")
def home():
    return redirect("/new-report")


@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200


def initialize():
    # Ensure the data directory exists before anything else
    os.makedirs(DATA_DIR, exist_ok=True)
    # =======================================
    # Initialize database and seed initial data
    # =======================================
    from models.schema import init_database
    from services.template_service import seed_templates
    from services.seed_doctors import seed_doctors
    # Create tables
    init_database()
    
    # Seed templates
    seed_templates()
    
    # Seed doctors
    seed_doctors()


# Ensure database and seed data exist when started via Gunicorn (not just __main__)
initialize()

if __name__ == "__main__":
    # =======================================
    # Run the application
    # =======================================
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)