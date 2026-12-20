"""
===============================================
Statistics routes
===============================================
"""

from flask import Blueprint, render_template, request
from models.database import getdb
from datetime import datetime
from config import DB_NAME

# =======================================
# Create Blueprint for statistics
# =======================================
stats_bp = Blueprint('stats', __name__)

@stats_bp.route("/stats")
def view_stats():
    """
    Display system statistics (patient and analysis counts for the selected or current month)
    """
    conn = getdb()
    cur = conn.cursor()

    # Read selected month from query string (if provided)
    selected_month = request.args.get('month')

    if not selected_month:
        # Default to the current month in YYYY-MM format
        selected_month = datetime.now().strftime("%Y-%m")

    # =======================================
    # Calculation logic:
    # Patient count = distinct patients 
    # in analysis_instances during the selected month
    # =======================================
    # Dates are stored as: YYYY-MM-DD HH:MM AM/PM
    # So we use LIKE 'YYYY-MM-%' to match the month
    month_pattern = f"{selected_month}-%"

    cur.execute("""
        SELECT COUNT(DISTINCT 
            CASE 
                WHEN p.patient_id_number IS NOT NULL AND TRIM(p.patient_id_number) != '' THEN TRIM(p.patient_id_number)
                ELSE TRIM(p.patient_name) || '_' || p.age || '_' || p.gender
            END
        ) 
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.created_at LIKE ?
    """, (month_pattern,))
    patients_count_row = cur.fetchone()
    patients_count = patients_count_row[0] if patients_count_row else 0

    # =======================================
    # Total analyses count
    # =======================================
    cur.execute("""
        SELECT COUNT(id) 
        FROM analysis_instances 
        WHERE created_at LIKE ?
    """, (month_pattern,))
    analyses_count_row = cur.fetchone()
    analyses_count = analyses_count_row[0] if analyses_count_row else 0

    # =======================================
    # Breakdown count per analysis type
    # =======================================
    cur.execute("""
        SELECT 
            COALESCE(custom_name, analysis_type) as display_name,
            COUNT(*) as count
        FROM analysis_instances
        WHERE created_at LIKE ?
        GROUP BY display_name
        ORDER BY count DESC
    """, (month_pattern,))
    analyses_breakdown = cur.fetchall()

    conn.close()

    return render_template(
        "stats.html", 
        selected_month=selected_month,
        patients_count=patients_count,
        analyses_count=analyses_count,
        analyses_breakdown=analyses_breakdown
    )