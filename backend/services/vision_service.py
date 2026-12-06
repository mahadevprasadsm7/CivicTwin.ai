import base64
import json
import os
import time
import urllib.request
import urllib.error

from pathlib import Path


# ======================================================
# CIVICTWIN AI - VISION AI SERVICE
# Supports: Gemini API, OpenAI API, and Local Ollama
# ======================================================

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://127.0.0.1:11434/api/generate"
)

MODEL_NAME = os.getenv("OLLAMA_MODEL", "qwen2.5vl:3b")

GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "{model}:generateContent"
)

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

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
    """Return a structured inspection report when AI vision is unavailable."""

    reason_note = (
        f" Reason: {reason}."
        if reason
        else ""
    )

    return (
        "Infrastructure Type:\n"
        "Pending visual classification\n\n"
        "Visible Damage:\n"
        "Automated AI visual analysis is currently unavailable because the "
        "configured AI vision service is offline or unreachable.\n\n"
        "Detailed Observations:\n"
        "The inspection photograph was uploaded and saved successfully, but "
        "automated visual inspection could not be completed at submission "
        f"time.{reason_note} Please review the uploaded image manually or "
        "configure Gemini, OpenAI, or local Ollama for automated analysis.\n\n"
        "Severity: Uncertain\n\n"
        "Recommended Maintenance Action:\n"
        "Perform a manual review of the uploaded photograph or schedule an "
        "on-site professional inspection."
    )


def _post_json(url, payload, headers=None, timeout=120, provider="Vision API"):
    """Send a JSON POST request and return parsed JSON response."""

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
        raise RuntimeError(f"{provider} error {error.code}: {details}") from error

    except urllib.error.URLError as error:
        raise RuntimeError(f"Cannot connect to {provider}: {error}") from error

    except (json.JSONDecodeError, TimeoutError, OSError) as error:
        raise RuntimeError(f"{provider} request failed: {error}") from error


def _discover_gemini_models(api_key):
    """Query Gemini ListModels API to find active generateContent text/vision models."""

    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": api_key},
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as response:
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

    # Prefer Flash models first (newest order from API or lexical descending)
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


def _analyse_with_gemini(image_data, mime_type, api_key):
    """Analyse an image using the Google Gemini REST API."""

    configured = os.getenv("GEMINI_MODEL", "").strip().removeprefix("models/")
    models_to_try = (
        [configured]
        if configured
        else ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": INSPECTION_PROMPT},
                    {"inline_data": {"mime_type": mime_type, "data": image_data}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1},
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
                timeout=90,
                provider="Gemini",
            )
            text = _extract_gemini_text(result)
            if not text:
                raise RuntimeError("Gemini returned an empty response.")

            return text

        except RuntimeError as error:
            last_error = error
            err_msg = str(error)
            is_retryable_status = any(
                f"Gemini error {code}:" in err_msg
                for code in (404, 429, 500, 502, 503, 504)
            )
            if not is_retryable_status:
                raise

            if "Gemini error 503:" in err_msg or "Gemini error 500:" in err_msg:
                time.sleep(1.0)
                try:
                    result = _post_json(
                        url,
                        payload,
                        headers={"x-goog-api-key": api_key},
                        timeout=90,
                        provider="Gemini",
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


def _analyse_with_openai(image_data, mime_type, api_key):
    """Analyse an image using the OpenAI Chat Completions Vision API."""

    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini"
    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": INSPECTION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{image_data}"},
                    },
                ],
            }
        ],
    }

    result = _post_json(
        OPENAI_API_URL,
        payload,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=90,
        provider="OpenAI",
    )

    choices = result.get("choices") or []
    message = choices[0].get("message") or {} if choices else {}
    text = (message.get("content") or "").strip()

    if not text:
        raise RuntimeError("OpenAI returned an empty response.")

    return text


def _analyse_with_ollama(image_data):
    """Analyse an image using a local Ollama server."""

    payload = {
        "model": os.getenv("OLLAMA_MODEL", MODEL_NAME),
        "prompt": INSPECTION_PROMPT,
        "images": [image_data],
        "stream": False,
        "options": {"temperature": 0.1},
    }

    result = _post_json(
        os.getenv("OLLAMA_URL", OLLAMA_URL),
        payload,
        timeout=300,
        provider="Ollama",
    )

    description = result.get("response", "").strip()
    if not description:
        raise RuntimeError("Ollama returned an empty response.")

    return description


def _select_provider():
    """Choose active vision provider from VISION_PROVIDER or available API keys."""

    preferred = os.getenv("VISION_PROVIDER", "auto").strip().lower()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if preferred == "gemini":
        if not gemini_key:
            raise RuntimeError("VISION_PROVIDER=gemini requires GEMINI_API_KEY.")
        return "gemini", gemini_key

    if preferred == "openai":
        if not openai_key:
            raise RuntimeError("VISION_PROVIDER=openai requires OPENAI_API_KEY.")
        return "openai", openai_key

    if preferred == "ollama":
        return "ollama", None

    if gemini_key:
        return "gemini", gemini_key
    if openai_key:
        return "openai", openai_key
    return "ollama", None


# ======================================================
# ANALYSE INFRASTRUCTURE IMAGE
# ======================================================

def analyse_infrastructure_image(image_path):

    image_path = Path(image_path)

    if not image_path.exists():

        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    mime_type = MIME_TYPES.get(image_path.suffix.lower(), "image/jpeg")

    with open(image_path, "rb") as file:

        image_data = base64.b64encode(
            file.read()
        ).decode("utf-8")

    provider, api_key = _select_provider()

    if provider == "gemini":
        return _analyse_with_gemini(image_data, mime_type, api_key)

    if provider == "openai":
        return _analyse_with_openai(image_data, mime_type, api_key)

    return _analyse_with_ollama(image_data)