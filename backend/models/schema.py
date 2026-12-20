"""
===============================================
Database table creation file
===============================================
Supports both PostgreSQL (when DATABASE_URL is set) and local SQLite.

Tables:
1. patients: Basic patient information
2. doctors: List of doctors
3. analysis_instances: Multiple analyses per patient
4. results: Analysis test results
5. lab_comments: Lab comments per analysis
6. analysis_templates: Predefined analysis templates
"""

from models.database import getdb, is_postgres


def init_database():
    """Create all database tables and run additive column migrations safely."""
    conn = getdb()
    cur = conn.cursor()
    pg = is_postgres()

    pk = "SERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY AUTOINCREMENT"

    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS patients (
            id {pk},
            patient_name TEXT NOT NULL,
            patient_id_number TEXT,
            phone TEXT,
            gender TEXT,
            age INTEGER,
            doctor_name TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS doctors (
            id {pk},
            doctor_name TEXT UNIQUE NOT NULL,
            specialization TEXT,
            is_active INTEGER DEFAULT 1
        )
    """)

    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS analysis_instances (
            id {pk},
            patient_id INTEGER NOT NULL,
            analysis_type TEXT NOT NULL,
            custom_name TEXT,
            created_at TEXT NOT NULL,
            pdf_path TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
        )
    """)

    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS results (
            id {pk},
            analysis_id INTEGER NOT NULL,
            field_name TEXT NOT NULL,
            field_value TEXT,
            unit TEXT,
            normal_range TEXT,
            field_type TEXT DEFAULT 'template',
            FOREIGN KEY (analysis_id) REFERENCES analysis_instances(id) ON DELETE CASCADE
        )
    """)

    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS lab_comments (
            id {pk},
            analysis_id INTEGER NOT NULL,
            comment TEXT,
            FOREIGN KEY (analysis_id) REFERENCES analysis_instances(id) ON DELETE CASCADE
        )
    """)

    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS analysis_templates (
            id {pk},
            analysis_name TEXT UNIQUE NOT NULL,
            fields TEXT NOT NULL
        )
    """)

    # Additive column migrations
    migrations = (
        ("analysis_instances", "sample_date", "TEXT"),
        ("analysis_instances", "share_token", "TEXT"),
        ("analysis_instances", "cloud_url", "TEXT"),
        ("patients", "comp_share_token", "TEXT"),
        ("patients", "comp_cloud_url", "TEXT"),
    )
    for table, column, col_type in migrations:
        if pg:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {col_type}")
        else:
            try:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
            except Exception:
                pass  # Column already exists

    conn.commit()
    conn.close()

    backend_name = "PostgreSQL" if pg else "SQLite"
    print(f"✅ Database initialized successfully ({backend_name}).")


if __name__ == "__main__":
    init_database()
