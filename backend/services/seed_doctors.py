"""
===============================================
Seed default doctors into the database
===============================================
"""

from models.database import getdb


def seed_doctors():
    """
    Seed default doctors
    """
    
    conn = getdb()
    cur = conn.cursor()

    # =======================================
    # Default doctors list
    # =======================================
    doctors = [
        ("Dr. Smith", ""),
        ("Dr. Patel", ""),
        ("Dr. Lee", ""),
    ]

    # =======================================
    # Insert doctors
    # =======================================
    for doctor_name, specialization in doctors:
        cur.execute("""
            INSERT OR IGNORE INTO doctors (doctor_name, specialization, is_active)
            VALUES (?, ?, 1)
        """, (doctor_name, specialization))

    # =======================================
    # Commit and close
    # =======================================
    conn.commit()
    conn.close()
    
    print("✅ Doctors seeded successfully.")


if __name__ == "__main__":
    seed_doctors()