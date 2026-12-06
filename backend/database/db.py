import sqlite3
import os
import random

# Database location
BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH = os.path.join(DATA_DIR, "civictwin.db")


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS assets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_code TEXT UNIQUE NOT NULL,
            asset_type TEXT NOT NULL,
            location TEXT NOT NULL,
            age INTEGER NOT NULL,
            condition_score INTEGER NOT NULL,
            usage_level INTEGER NOT NULL,
            past_incidents INTEGER NOT NULL,
            inspection_days INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Insert sample assets only when database is empty
    cursor.execute("SELECT COUNT(*) FROM assets")
    count = cursor.fetchone()[0]

    if count == 0:

        random.seed(42)

        asset_types = [
            "Road",
            "Bridge",
            "Streetlight",
            "Water Pipeline"
        ]

        locations = [
            "North Zone",
            "South Zone",
            "East Zone",
            "West Zone",
            "Central Zone"
        ]

        for i in range(1, 101):

            asset_type = random.choice(asset_types)
            location = random.choice(locations)

            age = random.randint(1, 40)
            condition = random.randint(20, 100)
            usage = random.randint(10, 100)
            incidents = random.randint(0, 8)
            inspection = random.randint(0, 180)

            cursor.execute("""
                INSERT INTO assets (
                    asset_code,
                    asset_type,
                    location,
                    age,
                    condition_score,
                    usage_level,
                    past_incidents,
                    inspection_days
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                f"CTA-{i:03d}",
                asset_type,
                location,
                age,
                condition,
                usage,
                incidents,
                inspection
            ))

    connection.commit()
    connection.close()


def get_all_assets():

    connection = get_connection()

    cursor = connection.cursor()

    cursor.execute("SELECT * FROM assets ORDER BY id")

    records = cursor.fetchall()

    connection.close()

    return [dict(record) for record in records]
