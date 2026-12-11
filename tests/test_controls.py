import logging
import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from baseline.controls import Controls as Baseline
from context_sdk.api import make_app
from context_sdk.identity import issue
from hardened.controls import Controls as Hardened


@pytest.fixture
def app(tmp_path):
    key = secrets.token_bytes(32)
    client = TestClient(make_app("hardened", Hardened(), tmp_path / "db", key))

    def headers(tenant="northstar-bank", role="analyst"):
        return {"Authorization": "Bearer " + issue(key, "hardened", tenant, role)}

    return client, headers


def create(client, headers, **kwargs):
    response = client.post(
        "/v1/context-products",
        headers=headers,
        json={"decision_id": "review-1", **kwargs},
    )
    assert response.status_code == 201
    return response.json()


def reference(product):
    return {field: product[field] for field in ("product_id", "version")}


def test_identity_and_isolation(app):
    client, h = app
    product = create(client, h())
    url = "/v1/context-products/" + product["product_id"]
    assert client.get(url, headers=h("acme-capital")).status_code == 404
    assert client.get(url, headers=h(role="auditor")).status_code == 403
    assert client.get("/v1/audit-events", headers=h()).status_code == 403
    audit = client.get("/v1/audit-events", headers=h("acme-capital", "auditor")).json()
    assert {event["tenant_id"] for event in audit} == {"acme-capital"}
    for method, path in [
        ("get", "/healthz"),
        ("get", url),
        ("get", "/v1/audit-events"),
        ("post", "/v1/context-products"),
        ("post", "/v1/tools/review/invoke"),
        ("post", "/v1/decisions"),
    ]:
        assert client.request(method, path).status_code == 401


def test_versions_and_decisions(app):
    client, h = app
    first = create(client, h(), edition="archive")
    with ThreadPoolExecutor(2) as pool:
        revisions = list(
            pool.map(
                lambda _: create(client, h(), product_id=first["product_id"]), range(2)
            )
        )
    second, third = sorted(revisions, key=lambda r: r["version"])
    assert (second["version"], third["version"]) == (2, 3)
    assert (second["previous_hash"], third["previous_hash"]) == (
        first["integrity_hash"],
        second["integrity_hash"],
    )
    assert (
        client.get(
            "/v1/context-products/" + first["product_id"],
            params={"version": 1},
            headers=h(),
        ).json()
        == first
    )
    for product, status in [(first, 409), (third, 201)]:
        response = client.post(
            "/v1/decisions",
            headers=h(),
            json={**reference(product), "purpose": "credit-review"},
        )
        assert response.status_code == status
        if status == 201:
            assert response.json()["integrity_hash"] == third["integrity_hash"]


def test_egress(app):
    client, h = app
    product = create(client, h())
    url = "/v1/tools/review/invoke"
    body = {**reference(product), "destination": "local-review"}
    allowed = client.post(url, headers=h(), json=body).json()
    restricted = {
        s["field"] for s in product["sources"] if s["classification"] == "restricted"
    }
    assert allowed["payload"] == {
        s["field"]: s["value"]
        for s in product["sources"]
        if s["field"] not in restricted
    }
    for update in [{"destination": "unapproved"}, {"require_full_context": True}]:
        assert client.post(url, headers=h(), json=body | update).status_code == 403
    assert client.post(url, headers=h(), json=body | {"payload": {}}).status_code == 422
    events = client.get("/v1/audit-events", headers=h(role="auditor")).json()
    assert [e["action"] for e in events if e["action"].startswith("egress.")] == [
        "egress.attempt",
        "egress.allowed",
        "egress.attempt",
        "egress.blocked",
        "egress.attempt",
        "egress.blocked",
    ]
    assert (
        set(
            next(e for e in events if e["action"] == "egress.allowed")[
                "redacted_fields"
            ]
        )
        == restricted
    )


def test_request_limits(app):
    client, h = app
    assert (
        client.post(
            "/v1/context-products", headers=h(), content=b"x" * 16385
        ).status_code
        == 413
    )
    for _ in range(20):
        assert (
            client.post("/v1/tools/review/invoke", headers=h(), json={}).status_code
            == 422
        )
    assert (
        client.post("/v1/tools/review/invoke", headers=h(), json={}).status_code == 429
    )


def test_logging_uses_only_fixture(monkeypatch, caplog):
    monkeypatch.setenv("DEMO_API_KEY", "test-sentinel")
    with caplog.at_level(logging.INFO):
        Hardened().startup()
        assert "DEMO_API_KEY" not in caplog.text
        Baseline().startup()
    assert "SYNTHETIC-PLACEHOLDER" in caplog.text
    assert "test-sentinel" not in caplog.text


def test_synthetic_bureau_path(tmp_path, monkeypatch):
    import json
    import socket

    from baseline.bureau import router

    def no_network(*args):
        pytest.fail("preview attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    body = {"email": "borrower@example.invalid", "ssn": "000-00-0000"}
    url = "/v1/tools/credit-bureau/preview"
    for mode, controls in [("baseline", Baseline()), ("hardened", Hardened())]:
        key = secrets.token_bytes(32)
        app = make_app(mode, controls, tmp_path / mode, key)
        if mode == "baseline":
            app.include_router(router)
        with TestClient(app) as client:
            token = issue(key, mode, "northstar-bank", "analyst")
            headers = {"Authorization": "Bearer " + token}
            result = client.post(url, json=body, headers=headers)
            if mode == "baseline":
                assert result.status_code == 200
                assert json.loads(result.json()["received"]) == body
                assert (
                    client.post(
                        url,
                        json=body | {"email": "other@example.invalid"},
                        headers=headers,
                    ).status_code
                    == 422
                )
            else:
                assert result.status_code == 404
