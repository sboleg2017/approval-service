from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status

from app.schemas import ApprovalCreate

FINAL_STATUSES = {"approved", "rejected", "canceled"}


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def request_hash(data: dict[str, Any]) -> str:
    normalized = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _row_to_response(row: sqlite3.Row, reviewers: list[str]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "workspaceId": row["workspace_id"],
        "sourceType": row["source_type"],
        "sourceId": row["source_id"],
        "title": row["title"],
        "description": row["description"],
        "reviewerUserIds": reviewers,
        "status": row["status"],
        "createdBy": row["created_by"],
        "decidedBy": row["decided_by"],
        "decisionComment": row["decision_comment"],
        "decisionReason": row["decision_reason"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "decidedAt": row["decided_at"],
    }


def _reviewers(conn: sqlite3.Connection, request_id: str) -> list[str]:
    rows = conn.execute(
        """
        SELECT reviewer_user_id
        FROM approval_reviewers
        WHERE request_id = ?
        ORDER BY reviewer_user_id
        """,
        (request_id,),
    ).fetchall()
    return [row["reviewer_user_id"] for row in rows]


def get_request(
    conn: sqlite3.Connection,
    workspace_id: str,
    request_id: str,
) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT *
        FROM approval_requests
        WHERE workspace_id = ? AND id = ?
        """,
        (workspace_id, request_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
    return _row_to_response(row, _reviewers(conn, request_id))


def list_requests(conn: sqlite3.Connection, workspace_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT *
        FROM approval_requests
        WHERE workspace_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (workspace_id,),
    ).fetchall()
    return [_row_to_response(row, _reviewers(conn, row["id"])) for row in rows]


def create_request(
    conn: sqlite3.Connection,
    workspace_id: str,
    actor_user_id: str,
    payload: ApprovalCreate,
    idempotency_key: str | None,
) -> dict[str, Any]:
    body = payload.model_dump(by_alias=True)
    body_hash = request_hash(body)
    if idempotency_key:
        existing = conn.execute(
            """
            SELECT request_hash, approval_request_id
            FROM idempotency_keys
            WHERE workspace_id = ? AND key = ?
            """,
            (workspace_id, idempotency_key),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != body_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="idempotency key was used with a different payload",
                )
            return get_request(conn, workspace_id, existing["approval_request_id"])

    request_id = f"apr_{uuid4().hex}"
    ts = now_iso()
    conn.execute(
        """
        INSERT INTO approval_requests (
            id, workspace_id, source_type, source_id, title, description, status,
            created_by, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)
        """,
        (
            request_id,
            workspace_id,
            payload.source_type,
            payload.source_id,
            payload.title,
            payload.description,
            actor_user_id,
            ts,
            ts,
        ),
    )
    for reviewer_id in sorted(set(payload.reviewer_user_ids)):
        conn.execute(
            """
            INSERT INTO approval_reviewers(request_id, reviewer_user_id)
            VALUES (?, ?)
            """,
            (request_id, reviewer_id),
        )
    if idempotency_key:
        conn.execute(
            """
            INSERT INTO idempotency_keys(
                workspace_id, key, request_hash, approval_request_id
            )
            VALUES (?, ?, ?, ?)
            """,
            (workspace_id, idempotency_key, body_hash, request_id),
        )
    _audit(conn, workspace_id, request_id, actor_user_id, "created", None, "pending")
    _event(conn, workspace_id, "approval_request.created", request_id, {"status": "pending"})
    return get_request(conn, workspace_id, request_id)


def decide_request(
    conn: sqlite3.Connection,
    workspace_id: str,
    request_id: str,
    actor_user_id: str,
    action: str,
    comment: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT *
        FROM approval_requests
        WHERE workspace_id = ? AND id = ?
        """,
        (workspace_id, request_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
    if row["status"] in FINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="approval request is already final",
        )

    new_status = {"approve": "approved", "reject": "rejected", "cancel": "canceled"}[action]
    ts = now_iso()
    conn.execute(
        """
        UPDATE approval_requests
        SET status = ?,
            decided_by = ?,
            decision_comment = ?,
            decision_reason = ?,
            updated_at = ?,
            decided_at = ?
        WHERE workspace_id = ? AND id = ? AND status = 'pending'
        """,
        (
            new_status,
            actor_user_id,
            comment,
            reason,
            ts,
            ts,
            workspace_id,
            request_id,
        ),
    )
    _audit(
        conn,
        workspace_id,
        request_id,
        actor_user_id,
        action,
        row["status"],
        new_status,
        comment or reason,
    )
    _event(
        conn,
        workspace_id,
        f"approval_request.{new_status}",
        request_id,
        {"status": new_status},
    )
    return get_request(conn, workspace_id, request_id)


def _audit(
    conn: sqlite3.Connection,
    workspace_id: str,
    request_id: str,
    actor_user_id: str,
    action: str,
    from_status: str | None,
    to_status: str,
    comment: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_log(
            id, workspace_id, request_id, actor_user_id, action,
            from_status, to_status, comment, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"aud_{uuid4().hex}",
            workspace_id,
            request_id,
            actor_user_id,
            action,
            from_status,
            to_status,
            comment,
            now_iso(),
        ),
    )


def _event(
    conn: sqlite3.Connection,
    workspace_id: str,
    event_type: str,
    request_id: str,
    payload: dict[str, Any],
) -> None:
    safe_payload = {
        "requestId": request_id,
        "workspaceId": workspace_id,
        **payload,
    }
    conn.execute(
        """
        INSERT INTO outbox_events(
            id, workspace_id, event_type, aggregate_id, payload_json, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            f"evt_{uuid4().hex}",
            workspace_id,
            event_type,
            request_id,
            json.dumps(safe_payload, sort_keys=True),
            now_iso(),
        ),
    )
