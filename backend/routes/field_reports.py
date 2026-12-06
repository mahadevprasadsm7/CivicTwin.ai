
import re
import sqlite3
import uuid

from pathlib import Path
from datetime import datetime, timezone

from flask import Blueprint, current_app, request, jsonify
from werkzeug.utils import secure_filename

from services.vision_service import (
    analyse_infrastructure_image,
    build_fallback_analysis
)


# ======================================================
# CIVICTWIN AI - FIELD REPORT MANAGEMENT
# ======================================================


# ======================================================
# 1. PROJECT DIRECTORIES
# ======================================================

PROJECT_DIR = Path(__file__).resolve().parents[2]

IMAGE_DIR = PROJECT_DIR / "uploads" / "images"

VIDEO_DIR = PROJECT_DIR / "uploads" / "videos"

DB_PATH = PROJECT_DIR / "data" / "civictwin.db"


IMAGE_DIR.mkdir(parents=True, exist_ok=True)

VIDEO_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH.parent.mkdir(parents=True, exist_ok=True)


# ======================================================
# 2. FLASK BLUEPRINT
# ======================================================

field_reports_bp = Blueprint(
    "field_reports",
    __name__
)


# ======================================================
# 3. ALLOWED FILE FORMATS
# ======================================================

ALLOWED_IMAGES = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp"
}

ALLOWED_VIDEOS = {
    ".mp4",
    ".mov",
    ".webm"
}

MAX_UPLOAD_SIZE = 25 * 1024 * 1024  # 25 MB


# ======================================================
# 4. EXTRACT SEVERITY FROM AI DESCRIPTION
# ======================================================

def extract_severity(description):

    if not description:
        return "Uncertain"

    # Handles:
    # Severity: Medium
    # **Severity**: Medium
    # Severity : High

    match = re.search(
        r"\*{0,2}\s*Severity\s*\*{0,2}\s*[:：]\s*"
        r"(Low|Medium|High|Critical|Uncertain)\b",
        description,
        re.IGNORECASE
    )

    if match:
        return match.group(1).capitalize()

    return "Uncertain"


# ======================================================
# 5. INITIALIZE SQLITE DATABASE
# ======================================================

def initialize_field_reports():

    connection = sqlite3.connect(DB_PATH)

    try:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS field_reports (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                report_id TEXT UNIQUE,

                media_filename TEXT,

                media_type TEXT,

                latitude REAL,

                longitude REAL,

                accuracy REAL,

                description TEXT,

                severity TEXT,

                created_at TEXT

            )
        """)

        connection.commit()

    finally:

        connection.close()


initialize_field_reports()


# ======================================================
# 6. CREATE FIELD INSPECTION REPORT
# ======================================================

@field_reports_bp.route(
    "/api/field-reports",
    methods=["POST"]
)

def create_field_report():

    uploaded_file = request.files.get("media")


    # --------------------------------------------------
    # VALIDATE UPLOADED FILE
    # --------------------------------------------------

    if not uploaded_file:

        return jsonify({
            "error": "Please upload a photograph or video."
        }), 400


    if not uploaded_file.filename:

        return jsonify({
            "error": "Invalid filename."
        }), 400


    raw_filename = uploaded_file.filename or ""
    extension = Path(raw_filename).suffix.lower()

    if extension not in ALLOWED_IMAGES | ALLOWED_VIDEOS:

        return jsonify({
            "error": "Unsupported media format."
        }), 400


    original_filename = secure_filename(raw_filename)

    # Preserve valid extension even when secure_filename strips non-ASCII stems
    if not original_filename or Path(original_filename).suffix.lower() != extension:
        stem = Path(original_filename).stem if original_filename else "inspection_media"
        stem = stem or "inspection_media"
        original_filename = f"{stem}{extension}"


    # --------------------------------------------------
    # CHECK UPLOAD SIZE
    # --------------------------------------------------

    if (
        request.content_length is not None
        and request.content_length > MAX_UPLOAD_SIZE
    ):

        return jsonify({
            "error": "File is too large. Maximum upload size is 25 MB."
        }), 413


    # --------------------------------------------------
    # VALIDATE GPS COORDINATES (OPTIONAL FALLBACK)
    # --------------------------------------------------

    raw_lat = (request.form.get("latitude") or "").strip()
    raw_lng = (request.form.get("longitude") or "").strip()
    raw_acc = (request.form.get("accuracy") or "").strip()

    latitude = None
    longitude = None
    accuracy = None

    try:

        if raw_lat or raw_lng:

            if not raw_lat or not raw_lng:
                raise ValueError(
                    "Both latitude and longitude are required when providing GPS coordinates."
                )

            latitude = float(raw_lat)
            longitude = float(raw_lng)
            accuracy = float(raw_acc) if raw_acc else 0.0

            if not -90 <= latitude <= 90:
                raise ValueError("Latitude must be between -90 and 90.")

            if not -180 <= longitude <= 180:
                raise ValueError("Longitude must be between -180 and 180.")

            if not 0 <= accuracy <= 100000:
                raise ValueError("Invalid GPS accuracy.")

    except (TypeError, ValueError) as error:

        return jsonify({
            "error": str(error) or "Invalid GPS information."
        }), 400


    # --------------------------------------------------
    # GENERATE UNIQUE REPORT ID
    # --------------------------------------------------

    report_id = str(uuid.uuid4())


    filename = f"{report_id}_{original_filename}"


    is_image = extension in ALLOWED_IMAGES

    media_type = "image" if is_image else "video"


    destination = IMAGE_DIR if is_image else VIDEO_DIR

    file_path = destination / filename


    # --------------------------------------------------
    # SAVE UPLOADED MEDIA
    # --------------------------------------------------

    try:

        uploaded_file.save(file_path)

    except OSError as error:

        return jsonify({
            "error": "Unable to save uploaded media.",
            "details": str(error)
        }), 500


    # --------------------------------------------------
    # DEFAULT VIDEO RESPONSE
    # --------------------------------------------------

    description = (
        "Video uploaded successfully. "
        "Automated video frame analysis is not yet enabled."
    )

    severity = "Uncertain"


    # --------------------------------------------------
    # 7. AI IMAGE ANALYSIS (WITH OFFLINE FALLBACK)
    # --------------------------------------------------

    ai_status = "not_applicable"
    ai_warning = None

    if is_image:

        try:

            description = analyse_infrastructure_image(
                file_path
            )

            severity = extract_severity(
                description
            )

            ai_status = "completed"

        except Exception as error:

            current_app.logger.warning(
                "Ollama image analysis unavailable, saving fallback report: %s",
                error
            )

            ai_status = "fallback"
            ai_warning = str(error)
            description = build_fallback_analysis(ai_warning)
            severity = "Uncertain"


    # --------------------------------------------------
    # 8. TIMESTAMP
    # --------------------------------------------------

    created_at = datetime.now(
        timezone.utc
    ).isoformat()


    # --------------------------------------------------
    # 9. SAVE REPORT IN SQLITE
    # --------------------------------------------------

    connection = sqlite3.connect(DB_PATH)

    try:

        connection.execute("""

            INSERT INTO field_reports (

                report_id,

                media_filename,

                media_type,

                latitude,

                longitude,

                accuracy,

                description,

                severity,

                created_at

            )

            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

        """, (

            report_id,

            filename,

            media_type,

            latitude,

            longitude,

            accuracy,

            description,

            severity,

            created_at

        ))


        connection.commit()


    except sqlite3.Error as error:

        connection.rollback()

        file_path.unlink(missing_ok=True)

        return jsonify({

            "error": "Unable to save the inspection report.",

            "details": str(error)

        }), 500


    finally:

        connection.close()


    # --------------------------------------------------
    # 10. RETURN SUCCESS RESPONSE
    # --------------------------------------------------

    return jsonify({

        "success": True,

        "report_id": report_id,

        "media_type": media_type,

        "latitude": latitude,

        "longitude": longitude,

        "accuracy": accuracy,

        "description": description,

        "severity": severity,

        "ai_status": ai_status,

        "ai_warning": ai_warning,

        "created_at": created_at

    }), 201


# ======================================================
# 11. GET ALL FIELD INSPECTION REPORTS
# ======================================================

@field_reports_bp.route(
    "/api/field-reports",
    methods=["GET"]
)

def get_field_reports():

    connection = sqlite3.connect(DB_PATH)

    connection.row_factory = sqlite3.Row

    try:

        rows = connection.execute("""

            SELECT *

            FROM field_reports

            ORDER BY id DESC

        """).fetchall()


        reports = [
            dict(row) for row in rows
        ]


        return jsonify(reports)


    finally:

        connection.close()