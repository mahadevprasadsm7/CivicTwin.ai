import base64
import io
import json
import os
import time
import urllib.request
import urllib.error

from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None
    ImageOps = None


# ======================================================
# CIVICTWIN AI - GEMINI VISION AI SERVICE
# ======================================================

GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "{model}:generateContent"
)

DEFAULT_GEMINI_MODELS = (
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
)

MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

INSPECTION_PROMPT = """
You are CivicTwin AI, an intelligent public infrastructure
inspection assistant.

Your task is to analyse the uploaded infrastructure photograph.

Carefully inspect the visible image.

Do not invent damage or assume something is damaged
without visible evidence.

Return your answer using EXACTLY the following headings:

Infrastructure Type:
Identify the infrastructure visible in the photograph.
Examples: Road, Bridge, Streetlight, Water Pipeline,
Footpath or Unknown.

Visible Damage:
Describe the damage that can actually be observed.
If no damage is visible, clearly state that.

Detailed Observations:
Explain the visible condition, location and approximate
extent of the damage where possible.
Do not invent measurements.

Severity: Low, Medium, High or Uncertain

Use these guidelines:

Low:
Minor visible damage that does not appear urgent.

Medium:
Noticeable damage that requires planned maintenance.

High:
Significant visible damage that requires prompt inspection
or repair.

Uncertain:
The photograph is unclear or insufficient to determine
the severity reliably.

Recommended Maintenance Action:
Suggest a practical maintenance action based only on
the visible evidence.

Important safety instructions:

1. Do not claim that an infrastructure asset is structurally safe.
2. Do not invent measurements, locations or hidden damage.
3. If the photograph is blurry, dark or unclear, say so.
4. Do not confuse shadows, patterns or reflections with damage.
5. Recommend professional inspection when the image alone
   cannot establish the actual condition.
6. Keep the report concise and professional.

Return all five sections, even if some findings are uncertain.
""".strip()


def build_fallback_analysis(reason=None):
    """Return a structured inspection report when Gemini vision is unavailable."""

    reason_note = f" Reason: {reason}." if reason else ""

    return (
        "Infrastructure Type:\n"
        "Pending visual classification\n\n"
        "Visible Damage:\n"
        "Automated AI visual analysis is currently unavailable because the "
        "Gemini vision service could not be reached.\n\n"
        "Detailed Observations:\n"
        "The inspection photograph was uploaded and saved successfully, but "
        "automated visual inspection could not be completed at submission "
        f"time.{reason_note} Please review the uploaded image manually or "
        "verify your GEMINI_API_KEY configuration.\n\n"
        "Severity: Uncertain\n\n"
        "Recommended Maintenance Action:\n"
        "Perform a manual review of the uploaded photograph or schedule an "
        "on-site professional inspection."
    )


def _post_json(url, payload, headers=None, timeout=45):
    """Send a JSON POST request to Gemini and return parsed JSON."""

    request_headers = {"Content-Type": "application/json"}
    if headers:
        request_headers.update(headers)

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=request_headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini error {error.code}: {details}") from error

    except urllib.error.URLError as error:
        raise RuntimeError(f"Cannot connect to Gemini: {error}") from error

    except (json.JSONDecodeError, TimeoutError, OSError) as error:
        raise RuntimeError(f"Gemini request failed: {error}") from error


def _discover_gemini_models(api_key):
    """Query Gemini ListModels API to find active generateContent Flash models."""

    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": api_key},
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        return []

    candidates = []
    for entry in data.get("models") or []:
        methods = entry.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue

        name = (entry.get("name") or "").removeprefix("models/")
        lower = name.lower()
        if not lower.startswith("gemini"):
            continue
        if any(
            skip in lower
            for skip in (
                "tts",
                "embedding",
                "imagen",
                "veo",
                "aqa",
                "live",
                "robotics",
                "computer-use",
            )
        ):
            continue
        candidates.append(name)

    flash_models = sorted(
        [m for m in candidates if "flash" in m.lower()],
        reverse=True,
    )
    other_models = [m for m in candidates if m not in flash_models]
    return flash_models + other_models


def _extract_gemini_text(result):
    """Extract generated text from a Gemini generateContent response payload."""

    candidates = result.get("candidates") or []
    parts = (
        (candidates[0].get("content") or {}).get("parts") or []
        if candidates
        else []
    )
    return "\n".join(part.get("text", "") for part in parts).strip()


def _encode_image_for_vision(image_path, max_dimension=1280):
    """Read and optionally resize/compress an image for fast Gemini upload."""

    raw_bytes = image_path.read_bytes()
    mime_type = MIME_TYPES.get(image_path.suffix.lower(), "image/jpeg")

    if Image is None:
        return base64.b64encode(raw_bytes).decode("utf-8"), mime_type

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if ImageOps is not None:
                img = ImageOps.exif_transpose(img)

            width, height = img.size
            if max(width, height) > max_dimension or len(raw_bytes) > 1_000_000:
                img.thumbnail((max_dimension, max_dimension))
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                buffer = io.BytesIO()
                img.save(buffer, format="JPEG", quality=85, optimize=True)
                return base64.b64encode(buffer.getvalue()).decode("utf-8"), "image/jpeg"
    except Exception:
        pass

    return base64.b64encode(raw_bytes).decode("utf-8"), mime_type


def _analyse_with_gemini(image_data, mime_type, api_key):
    """Analyse an image using the Google Gemini REST API with model failover."""

    configured = os.getenv("GEMINI_MODEL", "").strip().removeprefix("models/")
    models_to_try = [configured] if configured else list(DEFAULT_GEMINI_MODELS)

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": INSPECTION_PROMPT},
                    {"inline_data": {"mime_type": mime_type, "data": image_data}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 2048,
        },
    }

    last_error = None
    discovered = False
    index = 0

    while index < len(models_to_try):
        model = models_to_try[index]
        index += 1
        url = GEMINI_API_URL.format(model=model)

        try:
            result = _post_json(
                url,
                payload,
                headers={"x-goog-api-key": api_key},
                timeout=45,
            )
            text = _extract_gemini_text(result)
            if not text:
                raise RuntimeError("Gemini returned an empty response.")
            return text

        except RuntimeError as error:
            last_error = error
            err_msg = str(error)
            is_timeout = "timed out" in err_msg.lower()
            is_retryable = is_timeout or any(
                f"Gemini error {code}:" in err_msg
                for code in (404, 429, 500, 502, 503, 504)
            )
            if not is_retryable:
                raise

            if "Gemini error 503:" in err_msg or "Gemini error 500:" in err_msg:
                time.sleep(1.0)
                try:
                    result = _post_json(
                        url,
                        payload,
                        headers={"x-goog-api-key": api_key},
                        timeout=45,
                    )
                    text = _extract_gemini_text(result)
                    if text:
                        return text
                except RuntimeError as retry_error:
                    last_error = retry_error

            if not discovered:
                discovered = True
                for candidate in _discover_gemini_models(api_key):
                    if candidate not in models_to_try:
                        models_to_try.append(candidate)

    raise last_error or RuntimeError("No available Gemini model succeeded.")


# ======================================================
# ANALYSE INFRASTRUCTURE IMAGE
# ======================================================

def analyse_infrastructure_image(image_path):

    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    image_data, mime_type = _encode_image_for_vision(image_path)
    return _analyse_with_gemini(image_data, mime_type, api_key)
