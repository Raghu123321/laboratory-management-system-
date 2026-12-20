"""
===============================================
Reports list routes
===============================================
"""

import os
from config import DB_NAME
from config import PDF_OUTPUT_DIR as _PDF_DIR
import glob
from flask import Blueprint, render_template, redirect, request
from models.database import getdb

reports_bp = Blueprint('reports', __name__)


@reports_bp.route("/reports")
def reports_list():
    """
    Display list of all reports
    """
    
    conn = getdb()
    cur = conn.cursor()

    # Use COALESCE to display custom_name if set, otherwise analysis_type
    # Month filter
    selected_month = request.args.get('month', '')

    if selected_month:
        month_pattern = f"{selected_month}-%"
        cur.execute("""
        SELECT 
            a.id,
            p.patient_name,
            p.patient_id_number,
            COALESCE(a.custom_name, a.analysis_type) as analysis_display_name,
            a.created_at,
            p.id as patient_id
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.created_at LIKE ?
        ORDER BY a.id DESC
    """, (month_pattern,))
    else:
        cur.execute("""
        SELECT 
            a.id,
            p.patient_name,
            p.patient_id_number,
            COALESCE(a.custom_name, a.analysis_type) as analysis_display_name,
            a.created_at,
            p.id as patient_id
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        ORDER BY a.id DESC
    """)

    analyses = cur.fetchall()
    conn.close()

    return render_template("reports.html", patients=analyses, selected_month=selected_month)

@reports_bp.route("/delete-analysis/<int:analysis_id>", methods=["POST"])
def delete_analysis(analysis_id):
    """
    Delete a single analysis and update the comprehensive PDF
    """
    conn = getdb()
    cur = conn.cursor()

    # Fetch analysis info before deleting
    cur.execute("""
        SELECT a.analysis_type, a.pdf_path, a.patient_id, p.patient_name
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.id = ?
    """, (analysis_id,))
    row = cur.fetchone()

    if not row:
        conn.close()
        return "Analysis not found", 404

    analysis_type = row[0]
    pdf_path      = row[1]
    patient_id    = row[2]
    patient_name  = row[3]

    # Delete results and lab comment
    cur.execute("DELETE FROM results WHERE analysis_id = ?", (analysis_id,))
    cur.execute("DELETE FROM lab_comments WHERE analysis_id = ?", (analysis_id,))
    cur.execute("DELETE FROM analysis_instances WHERE id = ?", (analysis_id,))

    # Check how many standard analyses remain for the patient
    STANDALONE_ANALYSES = ['URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS', 'MICROBIOLOGY', 'LAP_REPORT']
    cur.execute("""
        SELECT COUNT(*) FROM analysis_instances
        WHERE patient_id = ? AND analysis_type NOT IN
        ('URINE_ANALYSIS','SEMEN_ANALYSIS','STOOL_ANALYSIS','MICROBIOLOGY','LAP_REPORT')
    """, (patient_id,))
    remaining_normal = cur.fetchone()[0]

    conn.commit()
    conn.close()

    # Delete individual PDF
    old_pattern = os.path.join(_PDF_DIR, '**', f"*_{analysis_id}.pdf")
    for f in glob.glob(old_pattern, recursive=True):
        if 'comprehensive' not in os.path.basename(f):
            try:
                os.remove(f)
            except:
                pass

    # Update comprehensive PDF
    if analysis_type not in STANDALONE_ANALYSES:
        pname_clean = patient_name.replace(" ", "_")
        import re
        pname_clean = re.sub(r'[\\/:*?"<>|]', '', pname_clean)

        # Delete old comprehensive PDF
        comp_pattern = os.path.join(_PDF_DIR, '**', f"{pname_clean}_comprehensive_{patient_id}.pdf")
        for f in glob.glob(comp_pattern, recursive=True):
            try:
                os.remove(f)
            except:
                pass

        # Regenerate only if 2+ standard analyses remain
        if remaining_normal >= 2:
            from services.pdf_service import generate_comprehensive_pdf
            generate_comprehensive_pdf(patient_id)

    return redirect("/reports")