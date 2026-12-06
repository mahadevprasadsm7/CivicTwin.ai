import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score


FEATURES = [
    "age",
    "condition_score",
    "usage_level",
    "past_incidents",
    "inspection_days"
]

MODEL_CACHE_PATH = Path(__file__).resolve().with_name("risk_model.joblib")


def train_model():

    np.random.seed(42)

    # Generate demonstration training data
    number_of_records = 2000

    age = np.random.randint(1, 51, number_of_records)
    condition = np.random.randint(10, 101, number_of_records)
    usage = np.random.randint(10, 101, number_of_records)
    incidents = np.random.randint(0, 11, number_of_records)
    inspection = np.random.randint(0, 366, number_of_records)

    # Synthetic risk score for academic demonstration
    risk_score = (
        (age / 50) * 0.25
        + ((100 - condition) / 100) * 0.40
        + (usage / 100) * 0.10
        + (incidents / 10) * 0.15
        + (inspection / 365) * 0.10
    )

    # Generate demonstration failure labels
    failure = (risk_score >= 0.55).astype(int)

    X = pd.DataFrame({
        "age": age,
        "condition_score": condition,
        "usage_level": usage,
        "past_incidents": incidents,
        "inspection_days": inspection
    })

    y = failure

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=42,
        stratify=y
    )

    model = RandomForestClassifier(
        n_estimators=150,
        max_depth=10,
        random_state=42,
        class_weight="balanced"
    )

    model.fit(X_train, y_train)

    predictions = model.predict(X_test)

    accuracy = accuracy_score(y_test, predictions)

    return model, accuracy


def load_or_train_model():
    """Load cached model for fast startup, retraining if cache is missing or stale."""

    if MODEL_CACHE_PATH.exists():
        try:
            cached = joblib.load(MODEL_CACHE_PATH)
            if (
                isinstance(cached, dict)
                and cached.get("sklearn_version") == sklearn.__version__
                and "model" in cached
                and "accuracy" in cached
            ):
                return cached["model"], cached["accuracy"]
        except Exception:
            pass

    trained_model, accuracy = train_model()

    try:
        joblib.dump(
            {
                "sklearn_version": sklearn.__version__,
                "model": trained_model,
                "accuracy": accuracy,
            },
            MODEL_CACHE_PATH,
        )
    except OSError:
        pass

    return trained_model, accuracy


def _format_prediction(probability):
    """Map failure probability percentage to risk level and recommendation."""

    if probability >= 65:
        risk = "High"
        recommendation = "Priority professional inspection required."

    elif probability >= 35:
        risk = "Medium"
        recommendation = "Schedule preventive maintenance."

    else:
        risk = "Low"
        recommendation = "Continue routine monitoring."

    return {
        "risk_probability": round(float(probability), 2),
        "risk_level": risk,
        "recommendation": recommendation
    }


# Load cached model or train when the application starts
model, model_accuracy = load_or_train_model()


def predict_risk(age, condition, usage, incidents, inspection):

    input_data = pd.DataFrame([{
        "age": age,
        "condition_score": condition,
        "usage_level": usage,
        "past_incidents": incidents,
        "inspection_days": inspection
    }], columns=FEATURES)

    probability = model.predict_proba(input_data)[0][1] * 100

    return _format_prediction(probability)


def predict_risk_batch(records):
    """Predict risk for a list of asset dicts in a single vectorized model call."""

    if not records:
        return []

    input_data = pd.DataFrame(
        [
            {
                "age": asset["age"],
                "condition_score": asset["condition_score"],
                "usage_level": asset["usage_level"],
                "past_incidents": asset["past_incidents"],
                "inspection_days": asset["inspection_days"],
            }
            for asset in records
        ],
        columns=FEATURES
    )

    probabilities = model.predict_proba(input_data)[:, 1] * 100

    return [_format_prediction(prob) for prob in probabilities]
