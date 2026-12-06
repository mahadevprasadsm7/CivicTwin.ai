# CivicTwin AI — Intelligent Public Infrastructure Monitoring & Predictive Maintenance

CivicTwin AI is a full-stack web application for monitoring public infrastructure assets, predicting failure risk with a machine learning model, planning prioritized maintenance, and conducting field inspections powered by **Google Gemini Vision AI**.

---

## Table of Contents

1. [Features](#features)
2. [Architecture Overview](#architecture-overview)
3. [Project Structure](#project-structure)
4. [Technology Stack](#technology-stack)
5. [Detailed Implementation](#detailed-implementation)
   - [Database Layer](#database-layer)
   - [Predictive Risk ML Model](#predictive-risk-ml-model)
   - [Field Inspection & Gemini Vision Pipeline](#field-inspection--gemini-vision-pipeline)
   - [Frontend Single-Page Application](#frontend-single-page-application)
6. [REST API Reference](#rest-api-reference)
7. [Local Setup & Running](#local-setup--running)
8. [Deployment on Render](#deployment-on-render)

---

## Features

- **Overview Dashboard**: Real-time summary cards (Total, High, Medium, and Low Risk assets), interactive Chart.js visualizations (Asset Type Doughnut Chart & Risk Level Bar Chart), and a Top 8 High-Priority Assets table.
- **Asset Monitoring**: Browse all registered infrastructure assets (`Road`, `Bridge`, `Streetlight`, `Water Pipeline`) with dynamic filtering by asset type and zone (`North`, `South`, `East`, `West`, `Central`).
- **AI Risk Prediction**: Interactive risk calculator predicting asset failure probability and maintenance recommendations from age, condition, usage intensity, past incidents, and days since last inspection.
- **Maintenance Planner**: Automatically lists `High` and `Medium` risk assets sorted by failure probability, with one-click UTF-8 CSV export (`CivicTwin_Maintenance_Report.csv`).
- **Field Inspection**:
  - **GPS Location**: Automatic browser Geolocation API capture with optional manual coordinate entry (or submission without GPS when unavailable).
  - **Live Camera & Media Upload**: Capture photos directly from a device camera (`getUserMedia` + `<canvas>`) or upload existing photographs (`.jpg`, `.jpeg`, `.png`, `.webp`) and videos (`.mp4`, `.mov`, `.webm`) up to 25 MB.
  - **Gemini Vision AI Analysis**: Automatically compresses large images, analyses visible infrastructure damage using Google Gemini Flash models with automatic model failover, extracts severity, stores reports in SQLite, and gracefully falls back to a manual review report if the API is unreachable.
  - **Inspection History**: Displays all past submitted field reports parsed into structured sections.

---

## Architecture Overview

```mermaid
flowchart LR
    User["Browser UI (HTML / CSS / JS + Chart.js)"] -->|REST JSON & Multipart Form| Flask["Flask Server (backend/app.py)"]
    Flask -->|Batch / Single Inference| ML["Random Forest Model (predictor.py + risk_model.joblib)"]
    Flask -->|Asset Queries| DB["SQLite (data/civictwin.db)"]
    Flask -->|Blueprint| FR["Field Reports API (field_reports.py)"]
    FR -->|Save Media| Disk["uploads/images & uploads/videos"]
    FR -->|Store Report| DB
    FR -->|Compressed Image + Prompt| Gemini["Google Gemini Vision REST API (vision_service.py)"]
```

---

## Project Structure

```text
CivicTwin_AI/
├── backend/
│   ├── app.py                     # Flask app entry point, dashboard/assets/predict/maintenance APIs, .env loader
│   ├── ai_model/
│   │   ├── predictor.py           # RandomForestClassifier training, joblib caching, batch & single prediction
│   │   └── risk_model.joblib      # Cached trained model (auto-generated on first startup; gitignored)
│   ├── database/
│   │   └── db.py                  # SQLite connection & assets table initialization + seeding
│   ├── routes/
│   │   ├── __init__.py
│   │   └── field_reports.py       # /api/field-reports POST & GET blueprint, upload & GPS validation
│   └── services/
│       └── vision_service.py      # Pillow image compression, Gemini REST client, model discovery & failover
├── frontend/
│   ├── templates/
│   │   └── index.html             # Single-page UI layout with 5 navigation views
│   └── static/
│       ├── css/
│       │   └── style.css          # Responsive dashboard & inspection report styling
│       └── js/
│           └── script.js          # Page routing, Chart.js rendering, camera/GPS, API calls, report parser
├── data/
│   └── civictwin.db               # SQLite database (auto-created; gitignored)
├── uploads/
│   ├── images/                    # Uploaded field inspection photographs (gitignored)
│   └── videos/                    # Uploaded field inspection videos (gitignored)
├── .env                           # Local environment variables (GEMINI_API_KEY, optional GEMINI_MODEL; gitignored)
├── .gitignore
├── LICENSE
├── render.yaml                    # Render Blueprint service configuration
└── requirements.txt               # Python dependencies
```

---

## Technology Stack

- **Backend**: Python 3.12+ / 3.14, Flask (`>=3.1.0`), Gunicorn (`>=23.0.0`), `python-dotenv`
- **Machine Learning**: `scikit-learn` (`RandomForestClassifier`), `pandas`, `numpy`, `joblib`
- **Image Processing & AI Vision**: `Pillow` (`PIL`), Google Gemini REST API (`generativelanguage.googleapis.com/v1beta`)
- **Database**: SQLite 3 (`data/civictwin.db`)
- **Frontend**: Semantic HTML5, CSS3 (Grid/Flexbox, responsive breakpoints at `1100px` and `700px`), Vanilla ES6+ JavaScript, Chart.js (CDN)

---

## Detailed Implementation

### Database Layer

Both tables live inside `data/civictwin.db`:

1. **`assets`** (`backend/database/db.py`):
   - Columns: `id`, `asset_code` (`UNIQUE`), `asset_type`, `location`, `age`, `condition_score`, `usage_level`, `past_incidents`, `inspection_days`, `created_at`.
   - On startup, `initialize_database()` checks if `assets` is empty and deterministically (`random.seed(42)`) seeds 100 sample assets (`CTA-001` through `CTA-100`) across 4 asset types and 5 geographic zones.

2. **`field_reports`** (`backend/routes/field_reports.py`):
   - Columns: `id`, `report_id` (`UUID4`, `UNIQUE`), `media_filename`, `media_type` (`image` or `video`), `latitude`, `longitude`, `accuracy`, `description`, `severity`, `created_at` (UTC ISO-8601).
   - `initialize_field_reports()` runs automatically when the blueprint is imported.

### Predictive Risk ML Model

Implemented in `backend/ai_model/predictor.py`:

- **Synthetic Training Data**: `train_model()` generates 2,000 records (`np.random.seed(42)`) across 5 features:
  - `age` (`1–50` years)
  - `condition_score` (`10–100`)
  - `usage_level` (`10–100`)
  - `past_incidents` (`0–10`)
  - `inspection_days` (`0–365`)
- **Labeling & Model**: Computes a weighted synthetic risk score:
  $$\text{risk\_score} = 0.25\left(\frac{\text{age}}{50}\right) + 0.40\left(\frac{100 - \text{condition}}{100}\right) + 0.10\left(\frac{\text{usage}}{100}\right) + 0.15\left(\frac{\text{incidents}}{10}\right) + 0.10\left(\frac{\text{inspection}}{365}\right)$$
  Assets with `risk_score >= 0.55` are labeled positive (`1`), split 80/20 stratified, and fit with `RandomForestClassifier(n_estimators=150, max_depth=10, random_state=42, class_weight="balanced")`.
- **Caching**: `load_or_train_model()` saves the trained model and `sklearn.__version__` to `backend/ai_model/risk_model.joblib` via `joblib` to skip retraining on subsequent starts.
- **Batch Inference**: `predict_risk_batch(records)` constructs a single `pandas.DataFrame` and scores all 100 assets in one vectorized `model.predict_proba()` call for `/api/dashboard`, `/api/assets`, and `/api/maintenance`.
- **Risk Thresholds**:
  - `>= 65%` → **High** (`"Priority professional inspection required."`)
  - `>= 35%` → **Medium** (`"Schedule preventive maintenance."`)
  - `< 35%` → **Low** (`"Continue routine monitoring."`)

### Field Inspection & Gemini Vision Pipeline

Implemented across `backend/routes/field_reports.py` and `backend/services/vision_service.py`:

1. **Upload Validation**:
   - Maximum payload size is 25 MB (`app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024`, with a JSON `413` error handler).
   - Allowed extensions: `.jpg`, `.jpeg`, `.png`, `.webp` (images) and `.mp4`, `.mov`, `.webm` (videos).
   - Filenames are sanitized via `werkzeug.utils.secure_filename` while preserving extensions when non-ASCII stems are stripped, and stored as `<uuid>_<filename>` under `uploads/images/` or `uploads/videos/`.
2. **GPS Validation**:
   - Coordinates are optional. When supplied, both `latitude` (`-90` to `90`) and `longitude` (`-180` to `180`) are required, with `accuracy` (`0` to `100000` metres, defaulting to `0.0`).
3. **Image Preprocessing (`_encode_image_for_vision`)**:
   - When `Pillow` is installed, images are EXIF-transposed (`ImageOps.exif_transpose`) and downscaled/compressed (`max_dimension=1280`, JPEG `quality=85`, `optimize=True`) whenever dimensions exceed `1280px` or file size exceeds `1 MB`, reducing latency and payload size.
4. **Gemini Vision Analysis (`_analyse_with_gemini`)**:
   - Requires `GEMINI_API_KEY` (loaded from environment or `.env`).
   - Sends `INSPECTION_PROMPT` + base64 image to `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `temperature: 0.1`, `maxOutputTokens: 2048`, and a `45s` per-attempt timeout.
   - **Automatic Failover**: Tries `DEFAULT_GEMINI_MODELS` (`gemini-3.8-flash` → `gemini-3.5-flash-lite` → `gemini-2.5-flash`, or `GEMINI_MODEL` if explicitly set). On `503`/`500` it performs a brief 1s retry, and on `404`, `429`, `5xx`, or request timeout it queries Gemini's `ListModels` endpoint (`_discover_gemini_models`) to discover active `generateContent` Flash models and fail over automatically.
   - **Severity Extraction & Fallback**: `extract_severity()` parses the `Severity:` heading (`Low`, `Medium`, `High`, `Critical`, `Uncertain`). If Gemini is unconfigured or all attempts fail, `build_fallback_analysis()` records a structured fallback report with `severity = "Uncertain"` and `ai_status = "fallback"` so field data and media are never lost. Video uploads are saved with `ai_status = "not_applicable"`.

### Frontend Single-Page Application

- **Navigation**: Sidebar `.nav-link` buttons toggle `.page.active` sections (`dashboard`, `assets`, `prediction`, `maintenance`, `field-inspection`) and stop the camera stream when navigating away from Field Inspection.
- **Performance**: `Chart.js` and `script.js` load with `defer`, and `loadDashboard()` fetches `/api/dashboard` and `/api/assets` concurrently with `Promise.all`.
- **Live Camera**: `startCamera()` requests the rear camera (`facingMode: { ideal: "environment" }`), `capturePhoto()` draws the video frame to `#camera-canvas`, converts it to a `JPEG` `File`, and populates `#field-photo` via `DataTransfer`.
- **Report Rendering & Security**: `parseAIReport()` parses Gemini's 5 headings case-insensitively (`Infrastructure Type`, `Visible Damage`, `Detailed Observations`, `Severity`, `Recommended Maintenance Action`) and renders all dynamic fields through `escapeHTML()` to prevent XSS.

---

## REST API Reference

| Method | Endpoint | Description | Request / Validation | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/` | Serves the single-page web UI (`index.html`). | — | HTML page (`200`) |
| `GET` | `/api/dashboard` | Summary counts by risk level, asset type counts, and model accuracy. | — | JSON (`200`) |
| `GET` | `/api/assets` | Lists all assets enriched with `risk_probability`, `risk_level`, and `recommendation`. | — | JSON array (`200`) |
| `POST` | `/api/predict` | Predicts failure risk for custom asset inputs. | JSON: `age` (`1–50`), `condition` (`Good`/`Average`/`Poor` or `10–100`), `usage` (`Low`/`Medium`/`High` or `10–100`), `incidents` (`0–10`), `inspection` (`0–365`) | JSON (`200` / `400`) |
| `GET` | `/api/maintenance` | Lists `High` and `Medium` risk assets sorted by `risk_probability` descending. | — | JSON array (`200`) |
| `POST` | `/api/field-reports` | Uploads inspection photo/video, runs Gemini analysis (for images), and saves report. | `multipart/form-data`: `media` (required, `<=25 MB`), optional `latitude`, `longitude`, `accuracy` | JSON (`201` / `400` / `413` / `500`) |
| `GET` | `/api/field-reports` | Retrieves all saved field inspection reports ordered newest first (`id DESC`). | — | JSON array (`200`) |

---

## Local Setup & Running

### 1. Activate the Virtual Environment & Install Dependencies
From inside `CivicTwin_AI`:

```powershell
# Create virtual environment (if not already created)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure `.env`
Open `.env` in the `CivicTwin_AI` root and add your Google Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
# Optional: leave GEMINI_MODEL unset to allow automatic Flash model failover
# GEMINI_MODEL=gemini-3.8-flash
```

*(Note: `backend/app.py` loads `.env` via `python-dotenv` when installed, or with a built-in fallback parser.)*

### 3. Run the Application

```powershell
python backend/app.py
```

Open **http://127.0.0.1:5000** in your browser.

---

## Deployment on Render

The repository includes `render.yaml` configured for Render Web Services:

- **Build Command**: `pip install -r requirements.txt`
- **Start Command**:
  ```bash
  gunicorn --chdir backend --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 300 app:app
  ```
- **Environment Variables** (set in Render Dashboard → **Environment**):
  - `PYTHON_VERSION` = `3.12.8`
  - `GEMINI_API_KEY` = `<your Gemini API key>`
  - *(Leave `GEMINI_MODEL` unset so automatic model failover stays enabled.)*

> **Storage Note**: Render's free tier uses an ephemeral filesystem, so new field reports in `data/civictwin.db` and files in `uploads/` reset when the instance restarts (the 100 sample assets are automatically re-seeded). For persistent storage across deploys, attach a Render Persistent Disk mounted to `data/` and `uploads/`.
