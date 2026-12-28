"""Tests for Prometheus /metrics exposition and bounded route label instrumentation."""

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_metrics_endpoint_records_requests_with_bounded_route_labels(client: TestClient) -> None:
    assert client.get("/health").status_code == 200

    reg = register_user(client)
    hdrs = auth_headers(reg["access_token"])
    ds = client.post("/api/v1/datasets", json={"name": "Metrics Probe"}, headers=hdrs).json()
    ds_id = ds["id"]
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=hdrs).status_code == 200

    # Also request nonexistent route to verify unmatched cardinality protection
    assert client.get("/nonexistent-random-probe-url").status_code == 404

    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers.get("content-type", "")
    body = resp.text

    assert "datavault_http_requests_total" in body
    assert "datavault_http_request_duration_seconds" in body
    assert 'path="/health"' in body
    assert 'path="/datasets/{dataset_id}"' in body
    # Raw UUID and arbitrary 404 URLs must never become Prometheus label values
    assert ds_id not in body
    assert "nonexistent-random-probe-url" not in body
