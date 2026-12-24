"""Reproducible ML evaluation tests comparing Isolation Forest vs robust Z-score baseline."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.ml.engine import detect_anomalies, detect_data_drift
from tests.conftest import auth_headers, register_user


def _precision_recall_f1(predicted: set[int], truth: set[int]) -> tuple[float, float, float]:
    tp = len(predicted & truth)
    precision = tp / len(predicted) if predicted else 0.0
    recall = tp / len(truth) if truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return precision, recall, f1


@pytest.mark.unit
def test_anomaly_detectors_vs_baseline_on_labeled_synthetic_data() -> None:
    rng = np.random.default_rng(123)
    n_inliers = 190
    n_outliers = 10
    inliers = pd.DataFrame(
        {
            "amount": rng.normal(100.0, 10.0, size=n_inliers),
            "qty": rng.normal(10.0, 1.5, size=n_inliers),
        }
    )
    outliers = pd.DataFrame(
        {
            "amount": rng.normal(260.0, 15.0, size=n_outliers),
            "qty": rng.normal(30.0, 2.0, size=n_outliers),
        }
    )
    df = pd.concat([inliers, outliers], ignore_index=True)
    truth = set(range(n_inliers, n_inliers + n_outliers))

    if_res = detect_anomalies(df, method="isolation_forest", contamination=0.05)
    rz_res = detect_anomalies(df, method="robust_zscore", z_threshold=3.0)

    if_pred = {a["row_index"] for a in if_res["anomalies"]}
    rz_pred = {a["row_index"] for a in rz_res["anomalies"]}

    _, _, if_f1 = _precision_recall_f1(if_pred, truth)
    _, _, rz_f1 = _precision_recall_f1(rz_pred, truth)

    assert if_f1 >= 0.85, f"Isolation Forest F1 unexpectedly low: {if_f1:.3f}"
    assert rz_f1 >= 0.85, f"Robust Z-score baseline F1 unexpectedly low: {rz_f1:.3f}"
    assert if_res["elapsed_ms"] >= 0
    assert "baseline_note" in if_res
    assert all("explanation" in a for a in if_res["anomalies"])


@pytest.mark.unit
def test_drift_detection_sensitivity_and_stability() -> None:
    rng = np.random.default_rng(7)
    base = pd.DataFrame(
        {
            "revenue": rng.normal(500.0, 50.0, size=300),
            "segment": rng.choice(["A", "B", "C"], size=300, p=[0.5, 0.3, 0.2]),
        }
    )
    stable = pd.DataFrame(
        {
            "revenue": rng.normal(500.0, 50.0, size=300),
            "segment": rng.choice(["A", "B", "C"], size=300, p=[0.5, 0.3, 0.2]),
        }
    )
    shifted = pd.DataFrame(
        {
            "revenue": rng.normal(680.0, 55.0, size=300),
            "segment": rng.choice(["A", "B", "C"], size=300, p=[0.1, 0.3, 0.6]),
        }
    )
    assert detect_data_drift(base, stable)["drift_detected"] is False
    drifted = detect_data_drift(base, shifted)
    assert drifted["drift_detected"] is True


@pytest.mark.integration
def test_ml_history_endpoints_return_persisted_runs(client: TestClient) -> None:
    reg_a = register_user(client, email="ml-a@acme-corp.io", organization_name="ML Org A")
    reg_b = register_user(client, email="ml-b@other-corp.io", organization_name="ML Org B")
    h_a = auth_headers(reg_a["access_token"])
    h_b = auth_headers(reg_b["access_token"])

    ds = client.post("/api/v1/datasets", json={"name": "Sensors"}, headers=h_a).json()
    ds_id = ds["id"]
    rows_v1 = "val\n" + "\n".join([str(10 + (i % 3)) for i in range(25)]) + "\n"
    rows_v2 = "val\n" + "\n".join([str(90 + (i % 4)) for i in range(25)]) + "\n"
    v1 = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("v1.csv", rows_v1.encode(), "text/csv")},
        headers=h_a,
    ).json()
    v2 = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("v2.csv", rows_v2.encode(), "text/csv")},
        headers=h_a,
    ).json()

    assert (
        client.post(
            f"/api/v1/intelligence/datasets/{ds_id}/anomalies",
            json={"method": "isolation_forest"},
            headers=h_a,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/intelligence/datasets/{ds_id}/drift",
            json={"baseline_version_id": v1["id"], "current_version_id": v2["id"]},
            headers=h_a,
        ).status_code
        == 200
    )

    anom_hist = client.get(f"/api/v1/intelligence/datasets/{ds_id}/anomalies/history", headers=h_a)
    drift_hist = client.get(f"/api/v1/intelligence/datasets/{ds_id}/drift/history", headers=h_a)
    assert anom_hist.status_code == 200 and len(anom_hist.json()) == 1
    assert drift_hist.status_code == 200 and len(drift_hist.json()) == 1
    assert drift_hist.json()[0]["drift_detected"] is True

    # Cross-tenant sees empty list (strict org scoping)
    assert (
        client.get(f"/api/v1/intelligence/datasets/{ds_id}/anomalies/history", headers=h_b).json()
        == []
    )
