"""
===============================================
Patient management routes
===============================================
Contains:
- Add a new report (new_report)
- View a specific report (view_report)
"""

import json
from datetime import datetime
import os
from config import PDF_OUTPUT_DIR, DB_NAME
import glob
from flask import Blueprint, render_template, request, redirect, send_file
from models.database import getdb, insert_returning_id
from services.pdf_service import generate_pdf

# =======================================
# Create Blueprint for patients
# =======================================
# Blueprints organize routes into separate files
patients_bp = Blueprint('patients', __name__)


@patients_bp.route("/search-patients")
def search_patients():
    """Search for an existing patient"""
    from flask import jsonify
    query = request.args.get('q', '').strip()
    if not query or len(query) < 2:
        return jsonify([])

    conn = getdb()
    cur = conn.cursor()
    cur.execute("""
        SELECT DISTINCT p.id, p.patient_name, p.patient_id_number, p.age, p.gender, p.phone, p.doctor_name
        FROM patients p
        WHERE LOWER(p.patient_name) LIKE LOWER(?) OR LOWER(p.patient_id_number) LIKE LOWER(?)
        ORDER BY p.id DESC
        LIMIT 10
    """, (f"%{query}%", f"%{query}%"))
    rows = cur.fetchall()
    conn.close()

    results = []
    for r in rows:
        results.append({
            "id": r[0],
            "name": r[1],
            "id_number": r[2] or "",
            "age": r[3] or "",
            "gender": r[4] or "",
            "phone": r[5] or "",
            "doctor": r[6] or ""
        })
    return jsonify(results)


@patients_bp.route("/next-test-number")
def next_test_number():
    """Return next sequential number for auto-filled 'test N' patient names."""
    import re
    from flask import jsonify

    conn = getdb()
    cur = conn.cursor()
    cur.execute("SELECT patient_name FROM patients WHERE LOWER(patient_name) LIKE 'test%'")
    rows = cur.fetchall()
    conn.close()

    max_num = 0
    for (name,) in rows:
        if not name:
            continue
        m = re.match(r'^\s*test\s*(\d+)\s*$', str(name), re.I)
        if m:
            num = int(m.group(1))
            if num > max_num:
                max_num = num
    return jsonify({"next_number": max_num + 1})


@patients_bp.route("/patient/<int:patient_id>")
def patient_history(patient_id):
    """Patient history page"""
    conn = getdb()
    cur = conn.cursor()

    cur.execute("SELECT * FROM patients WHERE id = ?", (patient_id,))
    patient = cur.fetchone()
    if not patient:
        conn.close()
        return "Patient not found", 404

    cur.execute("""
        SELECT id, COALESCE(custom_name, analysis_type) as display_name,
               analysis_type, created_at, pdf_path
        FROM analysis_instances
        WHERE patient_id = ?
        ORDER BY id DESC
    """, (patient_id,))
    analyses = cur.fetchall()
    conn.close()

    return render_template("patient_history.html", patient=patient, analyses=analyses)


@patients_bp.route("/new-report", methods=["GET", "POST"])
def new_report():
    """
    Add new report page
    
    Features:
    -----------
    - Supports multiple analyses
    - Processes each analysis separately
    - Generates a PDF for each analysis
    """
    
    # =======================================
    # Handle POST (form submission)
    # =======================================
    if request.method == "POST":
        
        # =======================================
        # Step 1: Collect patient data
        # =======================================
        patient_data = {
            "name": request.form.get("name"),
            "patient_id_number": request.form.get("patient_id_number"),
            "phone": request.form.get("phone"),
            "age": request.form.get("age"),
            "gender": request.form.get("gender"),
            "doctor_name": request.form.get("doctor_name"),
        }
        sample_date = request.form.get("sample_date", "").strip() or datetime.now().strftime("%Y-%m-%d")

        # =======================================
        # Step 2: Collect selected analyses
        # =======================================
        # selected_analyses is a list of analysis names
        selected_analyses = request.form.getlist("selected_analyses")
        
        # Ensure at least one analysis is selected
        if not selected_analyses:
            return "Please select at least one analysis type", 400

        # =======================================
        # Open database connection
        # =======================================
        conn = getdb()
        cur = conn.cursor()

        # =======================================
        # Step 3: Insert new patient or update existing one
        # =======================================
        created_at = datetime.now().strftime("%Y-%m-%d %I:%M %p")
        existing_patient_id = request.form.get("existing_patient_id", "").strip()

        if existing_patient_id:
            # Existing patient - update info and link new analyses
            patient_id = int(existing_patient_id)
            cur.execute("""
                UPDATE patients SET
                    patient_name = ?, patient_id_number = ?, phone = ?,
                    gender = ?, age = ?, doctor_name = ?
                WHERE id = ?
            """, (
                patient_data["name"], patient_data["patient_id_number"],
                patient_data["phone"], patient_data["gender"],
                patient_data["age"], patient_data["doctor_name"],
                patient_id
            ))
        else:
            # New patient
            patient_id = insert_returning_id(cur, """
                INSERT INTO patients
                (patient_name, patient_id_number, phone, gender, age, doctor_name, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                patient_data["name"], patient_data["patient_id_number"],
                patient_data["phone"], patient_data["gender"],
                patient_data["age"], patient_data["doctor_name"],
                created_at
            ))
        
        print(f"✅ Patient created with ID: {patient_id}")
        print(f"📋 Selected analyses: {selected_analyses}")

        # =======================================
        # Step 4: Process each analysis
        # =======================================
        import re
        analysis_entries = []  # Store (analysis_type, analysis_id) for saved analyses
        analysis_ids = []  # Store created analysis IDs
        
        for analysis_type in selected_analyses:
            print(f"\n🔬 Processing {analysis_type}...")
            
            # =======================================
            # Special handling for GENERAL template
            # =======================================
            if analysis_type.upper() == 'GENERAL':
                print("   📝 Processing GENERAL template...")
                
                # Get custom report name
                custom_name = request.form.get("GENERAL_custom_name", "").strip()
                if not custom_name:
                    custom_name = "General Report"  # Default name
                
                print(f"   📌 Custom name: {custom_name}")
                
                results_data = []
                
                # Collect all dynamic fields regardless of gaps from deleted middle rows
                general_indices = sorted({
                    int(m.group(1))
                    for k in request.form.keys()
                    for m in [re.match(r'^GENERAL_field_name_(\d+)$', k)]
                    if m
                })
                for field_counter in general_indices:
                    field_name = request.form.get(f"GENERAL_field_name_{field_counter}", "").strip()
                    field_value = request.form.get(f"GENERAL_field_value_{field_counter}", "").strip()
                    field_unit = request.form.get(f"GENERAL_field_unit_{field_counter}", "").strip()
                    field_range = request.form.get(f"GENERAL_field_range_{field_counter}", "").strip()
                    
                    if not field_name:
                        continue
                    
                    # Save only if a value is provided
                    if field_value:
                        results_data.append({
                            "field_name": field_name,
                            "field_value": field_value,
                            "unit": field_unit,
                            "normal_range": field_range
                        })
                        print(f"      ✓ {field_name}: {field_value} {field_unit}")
                
                print(f"   📊 Found {len(results_data)} custom fields")
            
            # =======================================
            # Handle standard templates
            # =======================================
            else:
                # --------------------------------------
                # 4.1: Fetch analysis template
                # --------------------------------------
                cur.execute("""
                    SELECT fields
                    FROM analysis_templates
                    WHERE analysis_name = ?
                """, (analysis_type.upper(),))
                
                template_row = cur.fetchone()
                
                if not template_row:
                    print(f"⚠️ Template not found for {analysis_type}")
                    continue
                
                template_fields = json.loads(template_row[0])

                # --------------------------------------
                # 4.2: Collect results for this analysis
                # --------------------------------------
                results_data = []
                
                for field in template_fields:
                    field_name = field["name"]
                    
                    value_key = f"{analysis_type}_{field_name}"
                    unit_key = f"{analysis_type}_{field_name}_unit"
                    range_key = f"{analysis_type}_{field_name}_range"
                    
                    value = request.form.get(value_key, "").strip()
                    unit = request.form.get(unit_key, "").strip()
                    normal_range = request.form.get(range_key, "").strip()
                    
                    # Fall back to template defaults if left empty
                    if not unit:
                        unit = field.get("unit", "")
                    if not normal_range:
                        normal_range = field.get("normal_range", "")
                    
                    if value:
                        results_data.append({
                            "field_name": field_name,
                            "field_value": value,
                            "unit": unit,
                            "normal_range": normal_range
                        })
                
                print(f"   📊 Found {len(results_data)} results")
            

            # --------------------------------------
            # 4.3: Insert analysis record
            # --------------------------------------
            # Include custom_name for GENERAL template
            if analysis_type.upper() == 'GENERAL':
                analysis_id = insert_returning_id(cur, """
                    INSERT INTO analysis_instances
                    (patient_id, analysis_type, custom_name, created_at, sample_date)
                    VALUES (?, ?, ?, ?, ?)
                """, (patient_id, analysis_type, custom_name, created_at, sample_date))
            else:
                analysis_id = insert_returning_id(cur, """
                    INSERT INTO analysis_instances
                    (patient_id, analysis_type, created_at, sample_date)
                    VALUES (?, ?, ?, ?)
                """, (patient_id, analysis_type, created_at, sample_date))

            analysis_ids.append(analysis_id)
            analysis_entries.append((analysis_type, analysis_id))
            print(f"   ✅ Analysis created with ID: {analysis_id}")

            # --------------------------------------
            # 4.4: Save results
            # --------------------------------------
            for result in results_data:
                cur.execute("""
                    INSERT INTO results (analysis_id, field_name, field_value, unit, normal_range, field_type)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (analysis_id, result["field_name"], result["field_value"], 
                      result["unit"], result["normal_range"], "template"))
            
            print(f"   ✅ Saved {len(results_data)} template results")
            
            # --------------------------------------
            # 4.5: Save custom fields
            # --------------------------------------
            custom_prefix = re.escape(analysis_type)
            custom_indices = sorted({
                int(m.group(1))
                for k in request.form.keys()
                for m in [re.match(rf'^{custom_prefix}_custom_name_(\d+)$', k)]
                if m
            })
            for custom_field_counter in custom_indices:
                field_name = request.form.get(f"{analysis_type}_custom_name_{custom_field_counter}", "").strip()
                field_value = request.form.get(f"{analysis_type}_custom_value_{custom_field_counter}", "").strip()
                field_unit = request.form.get(f"{analysis_type}_custom_unit_{custom_field_counter}", "").strip()
                field_range = request.form.get(f"{analysis_type}_custom_range_{custom_field_counter}", "").strip()
                
                if not field_name:
                    continue
                
                if field_value:  # Save only if a value is provided
                    cur.execute("""
                        INSERT INTO results (analysis_id, field_name, field_value, unit, normal_range, field_type)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (analysis_id, field_name, field_value, field_unit, field_range, "custom"))
                    print(f"      ✓ Custom: {field_name}: {field_value}")
            
            # --------------------------------------
            # 4.6: Save lab comment
            # --------------------------------------
            lab_comment_key = f"{analysis_type}_lab_comment"
            lab_comment = request.form.get(lab_comment_key, "").strip()
            
            if lab_comment:
                cur.execute("""
                    INSERT INTO lab_comments (analysis_id, comment)
                    VALUES (?, ?)
                """, (analysis_id, lab_comment))
                print(f"   💬 Lab Comment saved")

        # =======================================
        # Commit changes
        # =======================================
        conn.commit()
        conn.close()

        # =======================================
        # Steps 5 & 6: Generate PDFs in background so Save responds immediately
        # (serve_analysis_pdf / serve_comprehensive_pdf also generate on-demand if clicked early)
        # =======================================
        import threading
        from services.pdf_service import generate_comprehensive_pdf

        STANDALONE_ANALYSES = ('URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS', 'MICROBIOLOGY', 'LAP_REPORT')

        conn2 = getdb()
        cur2 = conn2.cursor()
        cur2.execute("""
            SELECT COUNT(*) FROM analysis_instances
            WHERE patient_id = ? AND analysis_type NOT IN
            ('URINE_ANALYSIS','SEMEN_ANALYSIS','STOOL_ANALYSIS','MICROBIOLOGY','LAP_REPORT')
        """, (patient_id,))
        total_normal = cur2.fetchone()[0]
        conn2.close()

        ids_to_build = list(analysis_ids)
        build_comp = total_normal >= 2

        def _build_pdfs_bg(a_ids, p_id, include_comp):
            for aid in a_ids:
                try:
                    generate_pdf(aid)
                except Exception as exc:
                    print(f"   ⚠️ PDF build failed for analysis {aid}: {exc}")
            if include_comp:
                try:
                    generate_comprehensive_pdf(p_id)
                except Exception as exc:
                    print(f"   ⚠️ Comprehensive PDF build failed for patient {p_id}: {exc}")

        threading.Thread(
            target=_build_pdfs_bg,
            args=(ids_to_build, patient_id, build_comp),
            daemon=True,
        ).start()

        # =======================================
        # Render success page
        # =======================================
        
        # Get active analysis tab from form
        active_analysis_name = request.form.get("active_analysis", "")
        
        # =======================================
        # Prepare data for success page
        # =======================================
        
        # Build list of saved analyses with IDs (aligned even if a template is missing)
        analyses_list = []
        for analysis_type, saved_id in analysis_entries:
            analyses_list.append({
                "id": saved_id,
                "name": analysis_type,
                "is_active": analysis_type == active_analysis_name
            })
        
        return render_template(
            "success.html", 
            patient_id=patient_id,
            patient=patient_data,
            analyses_list=analyses_list,  # Full saved list
            analyses_count=len(analysis_ids)
        )

    # =======================================
    # Handle GET (render form)
    # =======================================
    
    # Fetch data for the UI
    conn = getdb()
    cur = conn.cursor()
    
    # Fetch active doctors list
    cur.execute("""
        SELECT doctor_name 
        FROM doctors 
        WHERE is_active = 1
        ORDER BY doctor_name
    """)
    doctors = [row[0] for row in cur.fetchall()]
    
    # Fetch all templates
    cur.execute("""
        SELECT analysis_name, fields
        FROM analysis_templates
        ORDER BY analysis_name
    """)
    
    templates_data = {}
    for row in cur.fetchall():
        analysis_name = row[0]
        fields = json.loads(row[1])
        templates_data[analysis_name] = fields
    
    conn.close()
    
    # Render form template
    return render_template(
        "patient_form.html", 
        doctors=doctors,
        templates=templates_data
    )
    
 
@patients_bp.route("/reports/<int:report_id>")
def view_report(report_id):
    """
    View a specific report
    """
    conn = getdb()
    cur = conn.cursor()

    # Fetch analysis details + analysis_type
    cur.execute("""
        SELECT 
            a.id,
            p.patient_name,
            p.patient_id_number,
            p.phone,
            p.age,
            p.gender,
            p.doctor_name,
            COALESCE(a.custom_name, a.analysis_type) as analysis_display_name,
            a.created_at,
            a.patient_id,
            a.analysis_type
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.id = ?
    """, (report_id,))
    
    analysis = cur.fetchone()
    
    if not analysis:
        return "Report not found", 404
    
    patient_id = analysis[9]
    analysis_type = analysis[10]  # ✅ analysis_type

    # Fetch all analyses for this patient
    cur.execute("""
        SELECT 
            id, 
            COALESCE(custom_name, analysis_type) as display_name,
            analysis_type
        FROM analysis_instances
        WHERE patient_id = ?
        ORDER BY created_at
    """, (patient_id,))
    
    all_analyses = cur.fetchall()
    
    # Separate standard analyses from standalone ones
    STANDALONE_ANALYSES = ['URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS', 'MICROBIOLOGY', 'LAP_REPORT']
    
    normal_analyses = [a for a in all_analyses if a[2] not in STANDALONE_ANALYSES]
    
    # Show Print All only when there are 2+ standard analyses
    show_print_all = len(normal_analyses) >= 2

    # =======================================
    # Display results according to analysis type
    # =======================================
    SHOW_ALL_FIELDS = ['URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS']
    
    # Fetch saved results for this analysis only
    cur.execute("""
        SELECT field_name, field_value, unit, normal_range, field_type
        FROM results
        WHERE analysis_id = ?
        ORDER BY 
            CASE 
                WHEN field_type = 'template' THEN 1 
                WHEN field_type = 'custom' THEN 2 
            END,
            id
    """, (report_id,))
    
    saved_results = cur.fetchall()
    
    # If this analysis displays all template fields
    if analysis_type in SHOW_ALL_FIELDS:
        # Fetch analysis template
        cur.execute("""
            SELECT fields
            FROM analysis_templates
            WHERE analysis_name = ?
        """, (analysis_type,))
        
        template_row = cur.fetchone()
        
        if template_row:
            template_fields = json.loads(template_row[0])
            
            # Build dict of saved results (template fields only)
            saved_dict = {}
            for r in saved_results:
                if r[4] == 'template':  # field_type
                    saved_dict[r[0]] = r  # field_name -> row
            
            # Build complete results list
            results = []
            
            # Include every template field
            for field in template_fields:
                field_name = field["name"]
                
                if field_name in saved_dict:
                    # Saved field - use saved value
                    results.append(saved_dict[field_name])
                else:
                    # Empty field - add blank row
                    results.append((
                        field_name,
                        "",
                        field.get("unit", ""),
                        field.get("normal_range", ""),
                        "template"
                    ))
            
            # Append custom fields
            for r in saved_results:
                if r[4] == 'custom':
                    results.append(r)
        else:
            results = saved_results
    else:
        # Standard analysis - show saved fields only
        results = saved_results
    
    # Fetch lab comment
    cur.execute("""
        SELECT comment
        FROM lab_comments
        WHERE analysis_id = ?
    """, (report_id,))
    
    lab_comment_row = cur.fetchone()
    lab_comment = lab_comment_row[0] if lab_comment_row else None

    conn.close()

    return render_template(
        "report_view.html", 
        patient=analysis, 
        results=results,
        patient_id=patient_id,
        all_analyses=all_analyses,
        lab_comment=lab_comment,
        show_print_all=show_print_all  
    )


@patients_bp.route("/pdf/analysis/<int:analysis_id>")
def serve_analysis_pdf(analysis_id):
    """
    Open individual analysis PDF
    """
    import os
    import subprocess
    import platform
    from models.database import getdb, insert_returning_id
    
    conn = getdb()
    cur = conn.cursor()
    
    # Fetch PDF path (generate on-demand if background job hasn't finished yet)
    cur.execute("SELECT pdf_path FROM analysis_instances WHERE id = ?", (analysis_id,))
    result = cur.fetchone()
    conn.close()

    pdf_path = result[0] if result and result[0] else None
    if not pdf_path or not os.path.exists(pdf_path):
        pdf_path = generate_pdf(analysis_id)

    if pdf_path and os.path.exists(pdf_path):
        pdf_path = os.path.abspath(pdf_path)
        return send_file(
            pdf_path,
            mimetype='application/pdf',
            as_attachment=False,
            download_name=f'analysis_{analysis_id}.pdf'
        )
    else:
        return "PDF not found", 404


@patients_bp.route("/pdf/comprehensive/<int:patient_id>")
def serve_comprehensive_pdf(patient_id):
    """
    Open comprehensive PDF
    """
    import os
    import subprocess
    import platform
    from models.database import getdb, insert_returning_id
    from datetime import datetime
    
    conn = getdb()
    cur = conn.cursor()
    
    # Fetch patient name
    cur.execute("SELECT patient_name FROM patients WHERE id = ?", (patient_id,))
    patient = cur.fetchone()
    conn.close()
    
    if not patient:
        return "Patient not found", 404
    
    # Build filename - sanitize Windows-invalid characters and search all month folders
    import re
    patient_name = patient[0].replace(" ", "_")
    patient_name = re.sub(r'[\\/:*?"<>|]', '', patient_name)
    pdf_filename = f"{patient_name}_comprehensive_{patient_id}.pdf"
    now = datetime.now()
    year = now.strftime("%Y")
    month = now.strftime("%m")
    pdf_path = os.path.join(PDF_OUTPUT_DIR, year, month, pdf_filename)
    if not os.path.exists(pdf_path):
        matches = sorted(glob.glob(os.path.join(PDF_OUTPUT_DIR, '**', pdf_filename), recursive=True))
        if matches:
            pdf_path = matches[-1]
    if not os.path.exists(pdf_path):
        from services.pdf_service import generate_comprehensive_pdf
        generated = generate_comprehensive_pdf(patient_id)
        if generated:
            pdf_path = generated
    pdf_path = os.path.abspath(pdf_path)
    
    if os.path.exists(pdf_path):
        return send_file(
            pdf_path,
            mimetype='application/pdf',
            as_attachment=False,
            download_name=pdf_filename
        )
    else:
        return "Comprehensive PDF not found. Make sure you have 2+ standard analyses.", 404

@patients_bp.route("/edit-report/<int:analysis_id>", methods=["GET", "POST"])
def edit_report(analysis_id):
    """
    Edit an existing report
    """
    conn = getdb()
    cur = conn.cursor()

    if request.method == "POST":
        patient_id = request.form.get("patient_id", type=int)

        # Fetch old patient name before updating
        cur.execute("SELECT patient_name FROM patients WHERE id = ?", (patient_id,))
        old_name_row = cur.fetchone()
        old_patient_name = old_name_row[0] if old_name_row else ""
        new_patient_name = request.form.get("name", "").strip()
        name_changed = old_patient_name != new_patient_name
        sample_date = request.form.get("sample_date", "").strip() or datetime.now().strftime("%Y-%m-%d")

        # Fetch old patient info for change detection
        cur.execute("SELECT age, gender, doctor_name FROM patients WHERE id = ?", (patient_id,))
        old_data_row = cur.fetchone()
        old_age    = old_data_row[0] if old_data_row else ""
        old_gender = old_data_row[1] if old_data_row else ""
        old_doctor = old_data_row[2] if old_data_row else ""

        patient_data_changed = (
            name_changed or
            old_age    != request.form.get("age", "").strip() or
            old_gender != request.form.get("gender", "").strip() or
            old_doctor != request.form.get("doctor_name", "").strip()
        )

        # =======================================
        # 1. Update patient information
        # =======================================
        cur.execute("""
            UPDATE patients SET
                patient_name = ?, patient_id_number = ?, phone = ?,
                age = ?, gender = ?, doctor_name = ?
            WHERE id = ?
        """, (
            request.form.get("name", "").strip(),
            request.form.get("patient_id_number", "").strip(),
            request.form.get("phone", "").strip(),
            request.form.get("age", "").strip(),
            request.form.get("gender", "").strip(),
            request.form.get("doctor_name", "").strip(),
            patient_id
        ))

        # =======================================
        # 2. Fetch analysis type and old PDF path
        # =======================================
        cur.execute("SELECT analysis_type, pdf_path FROM analysis_instances WHERE id = ?", (analysis_id,))
        analysis_row = cur.fetchone()
        analysis_type = analysis_row[0]
        old_pdf_path = analysis_row[1]

        
        if analysis_type.upper() == 'GENERAL':
            custom_name = request.form.get("custom_name", "").strip() or "General Report"
            cur.execute("UPDATE analysis_instances SET custom_name = ?, sample_date = ? WHERE id = ?", (custom_name, sample_date, analysis_id))
        else:
            cur.execute("UPDATE analysis_instances SET sample_date = ? WHERE id = ?", (sample_date, analysis_id))

        # =======================================
        # 3. Collect comprehensive PDF info before closing DB
        # =======================================
        STANDALONE_ANALYSES = ['URINE_ANALYSIS', 'SEMEN_ANALYSIS', 'STOOL_ANALYSIS', 'MICROBIOLOGY', 'LAP_REPORT']
        needs_comprehensive = analysis_type not in STANDALONE_ANALYSES
        pat_id_for_comp = None
        pname_for_comp = None
        comp_count = 0

        if needs_comprehensive:
            pat_id_for_comp = patient_id
            cur.execute("SELECT patient_name FROM patients WHERE id = ?", (pat_id_for_comp,))
            pname_row = cur.fetchone()
            if pname_row:
                pname_for_comp = pname_row[0]

            cur.execute("""
                SELECT COUNT(*) FROM analysis_instances
                WHERE patient_id = ? AND analysis_type NOT IN
                ('URINE_ANALYSIS','SEMEN_ANALYSIS','STOOL_ANALYSIS','MICROBIOLOGY','LAP_REPORT')
            """, (pat_id_for_comp,))
            comp_count = cur.fetchone()[0]

        # =======================================
        # 4. Delete old results and comment
        # =======================================
        cur.execute("DELETE FROM results WHERE analysis_id = ?", (analysis_id,))
        cur.execute("DELETE FROM lab_comments WHERE analysis_id = ?", (analysis_id,))

        # =======================================
        # 5. Save new results
        # =======================================
        if analysis_type.upper() == 'GENERAL':
            i = 1
            while True:
                fname = request.form.get(f"field_name_{i}", "").strip()
                fval  = request.form.get(f"field_value_{i}", "").strip()
                funit = request.form.get(f"field_unit_{i}", "").strip()
                frange= request.form.get(f"field_range_{i}", "").strip()
                if not fname:
                    break
                if fval:
                    cur.execute(
                        "INSERT INTO results (analysis_id, field_name, field_value, unit, normal_range, field_type) VALUES (?,?,?,?,?,?)",
                        (analysis_id, fname, fval, funit, frange, "template")
                    )
                i += 1

        elif analysis_type.upper() == 'LAP_REPORT':
            title   = request.form.get("field_title", "").strip()
            content = request.form.get("field_content", "").strip()
            if title:
                cur.execute(
                    "INSERT INTO results (analysis_id, field_name, field_value, unit, normal_range, field_type) VALUES (?,?,?,?,?,?)",
                    (analysis_id, "title", title, "", "", "template")
                )
            if content:
                cur.execute(
                    "INSERT INTO results (analysis_id, field_name, field_value, unit, normal_range, field_type) VALUES (?,?,?,?,?,?)",
                    (analysis_id, "content", content, "", "", "template")
                )
        else:
            # Template-based analyses (URINE, SEMEN, STOOL, MICROBIOLOGY)
            cur.execute("SELECT fields FROM analysis_templates WHERE analysis_name = ?", (analysis_type,))
            trow = cur.fetchone()
            if trow:
                tfields = json.loads(trow[0])
                for field in tfields:
                    fname  = field["name"]
                    fval   = request.form.get(f"field_{fname}", "").strip()
                    funit  = request.form.get(f"unit_{fname}", field.get("unit", "")).strip()
                    frange = request.form.get(f"range_{fname}", field.get("normal_range", "")).strip()
                    if fval:
                        cur.execute(
                            "INSERT INTO results (analysis_id, field_name, field_value, unit, normal_range, field_type) VALUES (?,?,?,?,?,?)",
                            (analysis_id, fname, fval, funit, frange, "template")
                        )

            # Custom Fields
            i = 1
            while True:
                fname  = request.form.get(f"custom_name_{i}", "").strip()
                fval   = request.form.get(f"custom_value_{i}", "").strip()
                funit  = request.form.get(f"custom_unit_{i}", "").strip()
                frange = request.form.get(f"custom_range_{i}", "").strip()
                if not fname:
                    break
                if fval:
                    cur.execute(
                        "INSERT INTO results (analysis_id, field_name, field_value, unit, normal_range, field_type) VALUES (?,?,?,?,?,?)",
                        (analysis_id, fname, fval, funit, frange, "custom")
                    )
                i += 1

        # =======================================
        # 6. Save lab comment
        # =======================================
        lab_comment = request.form.get("lab_comment", "").strip()
        if lab_comment:
            cur.execute("INSERT INTO lab_comments (analysis_id, comment) VALUES (?, ?)", (analysis_id, lab_comment))

        # Fetch all analysis IDs for this patient before closing DB
        cur.execute("SELECT id FROM analysis_instances WHERE patient_id = ?", (patient_id,))
        all_patient_analysis_ids = [r[0] for r in cur.fetchall()]

        conn.commit()
        conn.close()

        # =======================================
        # 7. Delete old PDF and regenerate
        # =======================================
        # Delete current analysis PDF
        old_pattern = os.path.join(PDF_OUTPUT_DIR, '**', f"*_{analysis_id}.pdf")
        for old_file in glob.glob(old_pattern, recursive=True):
            if 'comprehensive' not in os.path.basename(old_file):
                try:
                    os.remove(old_file)
                except Exception:
                    pass

        generate_pdf(analysis_id)

        # If patient info changed, regenerate all other PDFs for this patient
        if patient_data_changed:
            for other_id in all_patient_analysis_ids:
                if other_id == analysis_id:
                    continue
                other_pattern = os.path.join(PDF_OUTPUT_DIR, '**', f"*_{other_id}.pdf")
                for old_file in glob.glob(other_pattern, recursive=True):
                    if 'comprehensive' not in os.path.basename(old_file):
                        try:
                            os.remove(old_file)
                        except Exception:
                            pass
                generate_pdf(other_id)

        # =======================================
        # 8. Update comprehensive PDF
        # =======================================
        if patient_data_changed and not needs_comprehensive:
            # Editing a standalone report changed patient info -> refresh comprehensive PDF if present
            from services.pdf_service import generate_comprehensive_pdf
            for search_name in set([old_patient_name, new_patient_name]):
                pname_clean = search_name.replace(" ", "_")
                pattern = os.path.join(PDF_OUTPUT_DIR, '**', f"{pname_clean}_comprehensive_{patient_id}.pdf")
                for old_comp in glob.glob(pattern, recursive=True):
                    try:
                        os.remove(old_comp)
                    except Exception:
                        pass
            cur2 = getdb().cursor()
            cur2.execute("""
                SELECT COUNT(*) FROM analysis_instances
                WHERE patient_id = ? AND analysis_type NOT IN
                ('URINE_ANALYSIS','SEMEN_ANALYSIS','STOOL_ANALYSIS','MICROBIOLOGY','LAP_REPORT')
            """, (patient_id,))
            comp_count2 = cur2.fetchone()[0]
            cur2.connection.close()
            if comp_count2 >= 2:
                generate_comprehensive_pdf(patient_id)

        if needs_comprehensive and pat_id_for_comp:
            from services.pdf_service import generate_comprehensive_pdf

            # Remove comprehensive PDFs under both old and new names for safety
            for search_name in set([old_patient_name, new_patient_name]):
                pname_clean = search_name.replace(" ", "_")
                pattern = os.path.join(PDF_OUTPUT_DIR, '**', f"{pname_clean}_comprehensive_{pat_id_for_comp}.pdf")
                for old_comp in glob.glob(pattern, recursive=True):
                    try:
                        os.remove(old_comp)
                    except Exception:
                        pass

            if comp_count >= 2:
                generate_comprehensive_pdf(pat_id_for_comp)

        return redirect(f"/reports/{analysis_id}")

    # =======================================
    # GET - prepare form data
    # =======================================
    cur.execute("""
        SELECT a.id, a.analysis_type, a.custom_name, a.patient_id,
               p.patient_name, p.patient_id_number, p.phone, p.age, p.gender, p.doctor_name,
               a.sample_date
        FROM analysis_instances a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.id = ?
    """, (analysis_id,))

    row = cur.fetchone()
    if not row:
        conn.close()
        return "Report not found", 404

    analysis_type = row[1]

    # Fetch results
    cur.execute("""
        SELECT field_name, field_value, unit, normal_range, field_type
        FROM results WHERE analysis_id = ?
        ORDER BY CASE WHEN field_type='template' THEN 1 ELSE 2 END, id
    """, (analysis_id,))
    results = cur.fetchall()

    results_dict = {}
    custom_fields = []
    for r in results:
        if r[4] == 'custom':
            custom_fields.append(r)
        else:
            results_dict[r[0]] = r

    # Fetch template fields
    template_fields = []
    if analysis_type not in ['GENERAL', 'LAP_REPORT']:
        cur.execute("SELECT fields FROM analysis_templates WHERE analysis_name = ?", (analysis_type,))
        t = cur.fetchone()
        if t:
            template_fields = json.loads(t[0])

    # Lab Comment
    cur.execute("SELECT comment FROM lab_comments WHERE analysis_id = ?", (analysis_id,))
    crow = cur.fetchone()
    lab_comment = crow[0] if crow else ""

    # Doctors
    cur.execute("SELECT doctor_name FROM doctors WHERE is_active = 1 ORDER BY doctor_name")
    doctors = [r[0] for r in cur.fetchall()]

    conn.close()

    sample_date = row[10] or datetime.now().strftime("%Y-%m-%d")
    return render_template("edit_report.html",
        analysis_id=analysis_id,
        analysis_type=analysis_type,
        row=row,
        sample_date=sample_date,
        results_dict=results_dict,
        custom_fields=custom_fields,
        template_fields=template_fields,
        lab_comment=lab_comment,
        doctors=doctors
    )