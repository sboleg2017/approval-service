from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import auth, create_payload


def test_create_and_get_request(client: TestClient) -> None:
    created = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload(),
        headers=auth(),
    )

    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "pending"
    assert body["workspaceId"] == "wks_1"
    assert body["reviewerUserIds"] == ["usr_1", "usr_2"]

    fetched = client.get(
        f"/api/v1/workspaces/wks_1/approval-requests/{body['id']}",
        headers=auth(actions="approval:read"),
    )

    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]


def test_workspace_isolation(client: TestClient) -> None:
    created = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload(),
        headers=auth("wks_1"),
    ).json()

    denied = client.get(
        f"/api/v1/workspaces/wks_1/approval-requests/{created['id']}",
        headers=auth("wks_2", "approval:read"),
    )
    missing = client.get(
        f"/api/v1/workspaces/wks_2/approval-requests/{created['id']}",
        headers=auth("wks_2", "approval:read"),
    )

    assert denied.status_code == 403
    assert missing.status_code == 404


def test_create_is_idempotent_with_matching_key(client: TestClient) -> None:
    headers = auth() | {"Idempotency-Key": "create-pub-123"}
    first = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload(),
        headers=headers,
    )
    second = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload(),
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]


def test_idempotency_key_rejects_different_payload(client: TestClient) -> None:
    headers = auth() | {"Idempotency-Key": "same-key"}
    client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload("First"),
        headers=headers,
    )

    response = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload("Second"),
        headers=headers,
    )

    assert response.status_code == 409


def test_final_status_cannot_change(client: TestClient) -> None:
    created = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload(),
        headers=auth(),
    ).json()
    approved = client.post(
        f"/api/v1/workspaces/wks_1/approval-requests/{created['id']}/approve",
        json={"comment": "Approved"},
        headers=auth(actions="approval:decide"),
    )
    rejected = client.post(
        f"/api/v1/workspaces/wks_1/approval-requests/{created['id']}/reject",
        json={"reason": "Brand tone is wrong"},
        headers=auth(actions="approval:decide"),
    )

    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert rejected.status_code == 409


def test_permissions_are_enforced(client: TestClient) -> None:
    response = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload(),
        headers=auth(actions="approval:read"),
    )

    assert response.status_code == 403


def test_audit_and_outbox_are_written(client: TestClient, db_path: Path) -> None:
    created = client.post(
        "/api/v1/workspaces/wks_1/approval-requests",
        json=create_payload(),
        headers=auth(),
    ).json()
    client.post(
        f"/api/v1/workspaces/wks_1/approval-requests/{created['id']}/cancel",
        json={"reason": "Draft was removed"},
        headers=auth(actions="approval:cancel"),
    )

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    audit_rows = conn.execute(
        "SELECT action, to_status FROM audit_log WHERE request_id = ? ORDER BY created_at",
        (created["id"],),
    ).fetchall()
    events = conn.execute(
        "SELECT event_type, payload_json FROM outbox_events WHERE aggregate_id = ? ORDER BY created_at",
        (created["id"],),
    ).fetchall()
    conn.close()

    assert [(row["action"], row["to_status"]) for row in audit_rows] == [
        ("created", "pending"),
        ("cancel", "canceled"),
    ]
    assert [row["event_type"] for row in events] == [
        "approval_request.created",
        "approval_request.canceled",
    ]
    assert "sourceId" not in events[-1]["payload_json"]
