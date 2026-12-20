"""
===============================================
print_routes.py
Print and PDF routes
===============================================
Contains:
- Open saved PDF file (open_pdf)
- Print page (print_report)
"""

import os
from flask import Blueprint, render_template, send_file
from models.database import getdb
from config import PDF_OUTPUT_DIR, DB_NAME

# =======================================
# Create Blueprint for printing
# =======================================
print_bp = Blueprint('print', __name__)


@print_bp.route("/PDF_OUTPUT_DIR/<int:report_id>")
def open_pdf(report_id):
    """
    Open saved PDF file
    
    Parameters:
    -----------
    report_id: int
        Analysis ID (analysis_id)
    
    Returns:
    --------
    PDF file displayed inline in browser
    
    Note:
    --------
    Fetches pdf_path from analysis_instances table
    """
    
    # =======================================
    # Open database connection
    # =======================================
    conn = getdb()
    cur = conn.cursor()
    
    # =======================================
    # Fetch PDF file path
    # =======================================
    # From analysis_instances table instead of patients
    cur.execute("""
        SELECT pdf_path 
        FROM analysis_instances 
        WHERE id = ?
    """, (report_id,))
    
    result = cur.fetchone()
    
    # =======================================
    # Close connection
    # =======================================
    conn.close()
    
    # =======================================
    # Send PDF file
    # =======================================
    pdf_path = result[0] if result and result[0] else None
    if not pdf_path or not os.path.exists(pdf_path):
        from services.pdf_service import generate_pdf
        pdf_path = generate_pdf(report_id)
    if pdf_path and os.path.exists(pdf_path):
        return send_file(
            pdf_path,
            mimetype='application/pdf',
            as_attachment=False,  # Display inline in browser (not download)
            download_name=f'report_{report_id}.pdf'
        )

    # =======================================
    # If file does not exist
    # =======================================
    return "PDF not found", 404


@print_bp.route("/print/<int:report_id>")
def print_report(report_id):
    """
    Print page
    """
    
    conn = getdb()
    cur = conn.cursor()

    # Include custom_name fallback
    cur.execute("""
        SELECT 
            p.patient_name,
            p.patient_id_number,
            p.phone,
            p.age,
            p.gender,
            p.doctor_name,
            COALESCE(a.custom_name, a.analysis_type) as analysis_display_name,
            a.created_at
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.id = ?
    """, (report_id,))
    
    analysis = cur.fetchone()

    # Fetch analysis results
    cur.execute("""
        SELECT field_name, field_value, unit, normal_range
        FROM results
        WHERE analysis_id = ?
    """, (report_id,))
    
    results = cur.fetchall()

    conn.close()

    return render_template("print.html", patient=analysis, results=results)

@print_bp.route("/print-single/<int:analysis_id>")
def print_single_report(analysis_id):
    """
    Print report for a single analysis
    
    Parameters:
    -----------
    analysis_id: int
        Analysis ID
    """
    # Same logic as print_report
    # for a single analysis
    return print_report(analysis_id)


@print_bp.route("/print-comprehensive/<int:patient_id>")
def print_comprehensive_report(patient_id):
    """
    Print comprehensive report for all standard patient analyses
    """
    conn = getdb()
    cur = conn.cursor()

    # Fetch patient information
    cur.execute("""
        SELECT patient_name, patient_id_number, phone, age, gender, doctor_name, created_at
        FROM patients
        WHERE id = ?
    """, (patient_id,))
    
    patient = cur.fetchone()

    # Exclude standalone analyses
    STANDALONE_ANALYSES = ['URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS', 'MICROBIOLOGY', 'LAP_REPORT']
    
    cur.execute("""
        SELECT 
            id, 
            COALESCE(custom_name, analysis_type) as analysis_display_name,
            analysis_type
        FROM analysis_instances
        WHERE patient_id = ?
        ORDER BY created_at
    """, (patient_id,))
    
    all_analyses = cur.fetchall()
    
    # Filter: standard analyses only
    analyses_list = [a for a in all_analyses if a[2] not in STANDALONE_ANALYSES]
    
    # Fetch results for each analysis
    all_results = []
    for analysis in analyses_list:
        analysis_id = analysis[0]
        analysis_name = analysis[1]  # Display name
        
        cur.execute("""
            SELECT field_name, field_value, unit, normal_range
            FROM results
            WHERE analysis_id = ?
        """, (analysis_id,))
        
        results = cur.fetchall()
        
        all_results.append({
            "analysis_type": analysis_name,  # Use display name
            "results": results
        })

    conn.close()

    return render_template("print_comprehensive.html", patient=patient, all_results=all_results)