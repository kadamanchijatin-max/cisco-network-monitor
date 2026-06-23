"""Isolation Forest anomaly detection for network metrics."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.ensemble import IsolationForest

FEATURE_COLUMNS = [
    "cpu_five_sec",
    "cpu_one_min",
    "memory_used_pct",
    "interfaces_up",
    "interfaces_down",
]

MIN_SAMPLES = 10
CONTAMINATION = 0.1
RANDOM_STATE = 42


def _prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    features = df[FEATURE_COLUMNS].copy()
    return features.fillna(0.0)


def train_and_predict(df: pd.DataFrame) -> pd.DataFrame:
    """
    Train Isolation Forest on all rows and return dataframe with is_anomaly column.
    Requires at least MIN_SAMPLES rows; otherwise marks all rows as normal.
    """
    result = df.copy()
    result["is_anomaly"] = False
    result["anomaly_score"] = 0.0

    if len(result) < MIN_SAMPLES:
        return result

    features = _prepare_features(result)
    model = IsolationForest(
        n_estimators=100,
        contamination=CONTAMINATION,
        random_state=RANDOM_STATE,
    )
    predictions = model.fit_predict(features)
    scores = model.decision_function(features)

    result["is_anomaly"] = predictions == -1
    result["anomaly_score"] = scores
    return result


def latest_is_anomaly(df: pd.DataFrame) -> bool:
    if df.empty or "is_anomaly" not in df.columns:
        return False
    return bool(df.iloc[-1]["is_anomaly"])


def load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


def append_metrics(path: Path, metrics: dict) -> pd.DataFrame:
    """Append one metrics row to CSV and return updated dataframe with anomalies."""
    row = {
        "timestamp": metrics["timestamp"],
        "cpu_five_sec": metrics.get("cpu_five_sec", 0.0),
        "cpu_one_min": metrics.get("cpu_one_min", 0.0),
        "cpu_five_min": metrics.get("cpu_five_min", 0.0),
        "memory_used_bytes": metrics.get("memory_used_bytes", 0.0),
        "memory_free_bytes": metrics.get("memory_free_bytes", 0.0),
        "memory_used_pct": metrics.get("memory_used_pct", 0.0),
        "interfaces_up": metrics.get("interfaces_up", 0),
        "interfaces_down": metrics.get("interfaces_down", 0),
        "interfaces_total": metrics.get("interfaces_total", 0),
    }

    path.parent.mkdir(parents=True, exist_ok=True)
    new_row = pd.DataFrame([row])

    if path.exists():
        existing = pd.read_csv(path)
        combined = pd.concat([existing, new_row], ignore_index=True)
    else:
        combined = new_row

    combined.to_csv(path, index=False)
    analyzed = train_and_predict(combined)
    analyzed.to_csv(path, index=False)
    return analyzed
