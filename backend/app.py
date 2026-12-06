
import os
import sys
from pathlib import Path

from flask import Flask, render_template, request, jsonify

# Load .env variables (uses python-dotenv when installed, or built-in fallback)
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
try:
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE)
except ImportError:
    if ENV_FILE.exists():
        for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value and key not in os.environ:
                os.environ[key] = value

# Ensure backend directory is importable regardless of launch working directory
BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from database.db import initialize_database, get_all_assets
from ai_model.predictor import predict_risk, predict_risk_batch, model_accuracy
from routes.field_reports import field_reports_bp


# =====================================================
# CIVICTWIN AI - FLASK APPLICATION
# =====================================================

app = Flask(
    __name__,
    template_folder="../frontend/templates",
    static_folder="../frontend/static",
    static_url_path="/static"
)

# Allow field inspection uploads up to 25 MB
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

# Register Field Inspection API
app.register_blueprint(field_reports_bp)

# Initialize asset database
initialize_database()


# =====================================================
# COMMON ASSET RISK ASSESSMENT
# =====================================================

def assess_asset(asset):

    result = predict_risk(
        asset["age"],
        asset["condition_score"],
        asset["usage_level"],
        asset["past_incidents"],
        asset["inspection_days"]
    )

    asset.update(result)

    return asset


def assess_assets(assets):
    """Assess all assets in one batch instead of calling the model per row."""

    predictions = predict_risk_batch(assets)

    for asset, result in zip(assets, predictions):
        asset.update(result)

    return assets


# =====================================================
# HOME PAGE
# =====================================================

@app.route("/")
def home():

    return render_template("index.html")


# =====================================================
# OVERVIEW DASHBOARD API
# =====================================================

@app.route("/api/dashboard")
def dashboard():

    assets = assess_assets(get_all_assets())

    total = len(assets)

    high = sum(
        1 for asset in assets
        if asset["risk_level"] == "High"
    )

    medium = sum(
        1 for asset in assets
        if asset["risk_level"] == "Medium"
    )

    low = sum(
        1 for asset in assets
        if asset["risk_level"] == "Low"
    )

    type_counts = {}

    for asset in assets:

        asset_type = asset["asset_type"]

        type_counts[asset_type] = (
            type_counts.get(asset_type, 0) + 1
        )

    return jsonify({

        "total_assets": total,

        "high_risk": high,

        "medium_risk": medium,

        "low_risk": low,

        "type_counts": type_counts,

        "model_accuracy": round(
            model_accuracy * 100, 2
        )

    })


# =====================================================
# ASSET MONITORING API
# =====================================================

@app.route("/api/assets")
def assets():

    records = get_all_assets()

    assessed = assess_assets(records)

    return jsonify(assessed)


# =====================================================
# AI RISK PREDICTION API
# =====================================================

@app.route("/api/predict", methods=["POST"])
def prediction():

    data = request.get_json(silent=True) or {}

    try:

        age = int(data["age"])

        condition_value = data["condition"]

        usage_value = data["usage"]

        # Convert dropdown selections into numerical
        # values expected by the Random Forest model.

        condition_map = {
            "Good": 90,
            "Average": 60,
            "Poor": 30
        }

        usage_map = {
            "Low": 25,
            "Medium": 60,
            "High": 90
        }

        if isinstance(condition_value, str):

            condition = condition_map.get(
                condition_value,
                int(condition_value)
                if condition_value.isdigit()
                else None
            )

        else:

            condition = int(condition_value)

        if isinstance(usage_value, str):

            usage = usage_map.get(
                usage_value,
                int(usage_value)
                if usage_value.isdigit()
                else None
            )

        else:

            usage = int(usage_value)

        if condition is None or usage is None:
            raise ValueError("Invalid condition or usage selection.")

        incidents = int(data["incidents"])

        inspection = int(data["inspection"])

        # Input validation

        if not 1 <= age <= 50:
            raise ValueError("Asset age must be between 1 and 50.")

        if not 10 <= condition <= 100:
            raise ValueError("Condition must be between 10 and 100.")

        if not 10 <= usage <= 100:
            raise ValueError("Usage must be between 10 and 100.")

        if not 0 <= incidents <= 10:
            raise ValueError("Previous incidents must be between 0 and 10.")

        if not 0 <= inspection <= 365:
            raise ValueError("Inspection days must be between 0 and 365.")

    except (KeyError, ValueError, TypeError) as error:

        return jsonify({
            "error": str(error)
        }), 400

    result = predict_risk(
        age,
        condition,
        usage,
        incidents,
        inspection
    )

    return jsonify(result)


# =====================================================
# MAINTENANCE PLANNER API
# =====================================================

@app.route("/api/maintenance")
def maintenance():

    assets = assess_assets(get_all_assets())

    priority_assets = [
        asset for asset in assets
        if asset["risk_level"] in ["High", "Medium"]
    ]

    priority_assets.sort(
        key=lambda asset: asset["risk_probability"],
        reverse=True
    )

    return jsonify(priority_assets)


# =====================================================
# ERROR HANDLING
# =====================================================

@app.errorhandler(413)
def file_too_large(error):

    return jsonify({
        "error": "Uploaded file exceeds the 25 MB limit."
    }), 413


# =====================================================
# START FLASK SERVER
# =====================================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
        use_reloader=False
    )
