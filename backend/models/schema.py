"""
===============================================
Database table creation file
===============================================
This file defines all tables in the database.
Used on application startup to create tables if they do not exist.

Tables:
---------
1. patients: Basic patient information
2. doctors: List of doctors
3. analysis_instances: Multiple analyses per patient
4. results: Analysis test results
5. analysis_templates: Predefined analysis templates
"""

import sqlite3
from config import DB_NAME


def init_database():
    """
    Function to create all database tables.
    
    Purpose:
    ---------
    - Opens a connection to the database
    - Creates tables if they do not exist (CREATE TABLE IF NOT EXISTS)
    - Commits the changes
    - Closes the connection
    
    Note:
    --------
    IF NOT EXISTS means: create the table only if it does not already exist.
    Benefit: this function can be run multiple times safely.
    """
    
    # =======================================
    # Open database connection
    # =======================================
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    # =======================================
    # Patients table (patients)
    # =======================================
    # Stores: basic patient details only
    # Note: analysis_type was moved to analysis_instances
    cur.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            -- Unique patient identifier (auto-incremented)
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            -- Patient full name
            patient_name TEXT NOT NULL,
            
            -- National ID number
            patient_id_number TEXT,
            
            -- Phone number
            phone TEXT,
            
            -- Gender (Male/Female)
            gender TEXT,
            
            -- Age (integer)
            age INTEGER,
            
            -- Referring doctor name
            -- May be linked to doctors table later
            doctor_name TEXT,
            
            -- Record creation date and time (first visit)
            created_at TEXT NOT NULL
        )
    """)

    # =======================================
    # Doctors table (doctors)
    # =======================================
    # Stores: list of doctors available in the dropdown
    # Benefit: easy to add/edit without changing code
    cur.execute("""
        CREATE TABLE IF NOT EXISTS doctors (
            -- Unique doctor identifier
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            -- Doctor full name
            -- UNIQUE: prevents duplicate doctor names
            doctor_name TEXT UNIQUE NOT NULL,
            
            -- Specialization (optional)
            specialization TEXT,
            
            -- Active or inactive
            -- 1 = active (shown in dropdown)
            -- 0 = inactive (hidden)
            is_active INTEGER DEFAULT 1
        )
    """)

    # =======================================
    # Analyses table (analysis_instances)
    # =======================================
    # Stores: each analysis as a separate row
    # Example: a patient with CBC + RFT = two rows here
    cur.execute("""
        CREATE TABLE IF NOT EXISTS analysis_instances (
            -- Unique analysis identifier
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            -- Patient ID
            patient_id INTEGER NOT NULL,
            
            -- Analysis type (CBC, RFT, GENERAL, etc.)
            analysis_type TEXT NOT NULL,
            
            -- Custom analysis name (for GENERAL template)
            custom_name TEXT,
            
            -- Analysis creation date and time
            created_at TEXT NOT NULL,
            
            -- PDF file path
            pdf_path TEXT,
            
            -- Foreign key
            FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
        )
    """)

    # =======================================
    # Results table (results)
    # =======================================
    # Stores: analysis results - one row per field
    # Important note: patient_id was changed to analysis_id
    cur.execute("""
        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_id INTEGER NOT NULL,
            field_name TEXT NOT NULL,
            field_value TEXT,
            unit TEXT,
            normal_range TEXT,
            
            -- Field type ('template' or 'custom')
            field_type TEXT DEFAULT 'template',
            
            FOREIGN KEY (analysis_id) REFERENCES analysis_instances(id) ON DELETE CASCADE
        )
    """)
    
    # =======================================
    # Lab comments table (lab_comments)
    # =======================================
    cur.execute("""
        CREATE TABLE IF NOT EXISTS lab_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_id INTEGER NOT NULL,
            comment TEXT,
            FOREIGN KEY (analysis_id) REFERENCES analysis_instances(id) ON DELETE CASCADE
        )
    """)

    # =======================================
    # Templates table (analysis_templates)
    # =======================================
    # Stores: predefined analysis templates (CBC, RFT, etc.)
    # Each row = one template with its fields
    cur.execute("""
        CREATE TABLE IF NOT EXISTS analysis_templates (
            -- Unique template identifier
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            -- Analysis name (CBC, SEROLOGY, etc.)
            -- UNIQUE prevents duplicate names
            analysis_name TEXT UNIQUE NOT NULL,
            
            -- Fields stored as JSON
            -- Example: [{"name": "wbc", "unit": "10^9/l"}, ...]
            fields TEXT NOT NULL
        )
    """)

    # =======================================
    # Save changes
    # =======================================
    # commit() persists all changes to the database
    # Without commit(), changes are not saved!
    # =======================================
    # Migration: add sample_date, QR share_token & cloud_url columns if missing
    # =======================================
    for migration_sql in (
        "ALTER TABLE analysis_instances ADD COLUMN sample_date TEXT",
        "ALTER TABLE analysis_instances ADD COLUMN share_token TEXT",
        "ALTER TABLE analysis_instances ADD COLUMN cloud_url TEXT",
        "ALTER TABLE patients ADD COLUMN comp_share_token TEXT",
        "ALTER TABLE patients ADD COLUMN comp_cloud_url TEXT",
    ):
        try:
            cur.execute(migration_sql)
        except Exception:
            pass  # Column already exists

    conn.commit()
    
    # =======================================
    # Close connection
    # =======================================
    # Important: always close the connection when done
    conn.close()
    
    # Print success message
    print("✅ Database initialized successfully.")


# =======================================
# Run if this file is executed directly
# =======================================
# Meaning: running `python schema.py`
# executes the code below
if __name__ == "__main__":
    init_database()