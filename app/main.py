from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from collections.abc import Generator

from fastapi import Depends, FastAPI, Header, Response, status

from app.auth import Principal, get_principal
from app.config import get_settings
from app.db import apply_migrations, connect, transaction
from app.repository import create_request, decide_request, get_request, list_requests
from app.schemas import (
    ApprovalCreate,
    ApprovalListResponse,
    ApprovalResponse,
    ApproveRequest,
    CancelRequest,
    RejectRequest,
)


def create_app(database_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(app.state.database_url)
        apply_migrations(conn)
        conn.close()
        yield

    app = FastAPI(title=get_settings().app_name, lifespan=lifespan)
    app.state.database_url = database_url or get_settings().database_url

    def get_db() -> Generator[sqlite3.Connection, None, None]:
        conn = connect(app.state.database_url)
        try:
            yield conn
        finally:
            conn.close()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready(db: sqlite3.Connection = Depends(get_db)) -> dict[str, str]:
        db.execute("SELECT 1").fetchone()
        return {"status": "ready"}

    @app.post(
        "/api/v1/workspaces/{workspace_id}/approval-requests",
        response_model=ApprovalResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_approval_request(
        workspace_id: str,
        payload: ApprovalCreate,
        response: Response,
        principal: Principal = Depends(get_principal),
        db: sqlite3.Connection = Depends(get_db),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> dict:
        principal.require_workspace(workspace_id)
        principal.require_action("approval:create")
        with transaction(db):
            result = create_request(
                db,
                workspace_id,
                principal.user_id,
                payload,
                idempotency_key,
            )
        if idempotency_key:
            response.headers["Idempotency-Key"] = idempotency_key
        return result

    @app.get(
        "/api/v1/workspaces/{workspace_id}/approval-requests",
        response_model=ApprovalListResponse,
    )
    def list_approval_requests(
        workspace_id: str,
        principal: Principal = Depends(get_principal),
        db: sqlite3.Connection = Depends(get_db),
    ) -> dict:
        principal.require_workspace(workspace_id)
        principal.require_action("approval:read")
        return {"items": list_requests(db, workspace_id)}

    @app.get(
        "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}",
        response_model=ApprovalResponse,
    )
    def get_approval_request(
        workspace_id: str,
        request_id: str,
        principal: Principal = Depends(get_principal),
        db: sqlite3.Connection = Depends(get_db),
    ) -> dict:
        principal.require_workspace(workspace_id)
        principal.require_action("approval:read")
        return get_request(db, workspace_id, request_id)

    @app.post(
        "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/approve",
        response_model=ApprovalResponse,
    )
    def approve_approval_request(
        workspace_id: str,
        request_id: str,
        payload: ApproveRequest,
        principal: Principal = Depends(get_principal),
        db: sqlite3.Connection = Depends(get_db),
    ) -> dict:
        principal.require_workspace(workspace_id)
        principal.require_action("approval:decide")
        with transaction(db):
            return decide_request(
                db,
                workspace_id,
                request_id,
                principal.user_id,
                "approve",
                comment=payload.comment,
            )

    @app.post(
        "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/reject",
        response_model=ApprovalResponse,
    )
    def reject_approval_request(
        workspace_id: str,
        request_id: str,
        payload: RejectRequest,
        principal: Principal = Depends(get_principal),
        db: sqlite3.Connection = Depends(get_db),
    ) -> dict:
        principal.require_workspace(workspace_id)
        principal.require_action("approval:decide")
        with transaction(db):
            return decide_request(
                db,
                workspace_id,
                request_id,
                principal.user_id,
                "reject",
                reason=payload.reason,
            )

    @app.post(
        "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/cancel",
        response_model=ApprovalResponse,
    )
    def cancel_approval_request(
        workspace_id: str,
        request_id: str,
        payload: CancelRequest,
        principal: Principal = Depends(get_principal),
        db: sqlite3.Connection = Depends(get_db),
    ) -> dict:
        principal.require_workspace(workspace_id)
        principal.require_action("approval:cancel")
        with transaction(db):
            return decide_request(
                db,
                workspace_id,
                request_id,
                principal.user_id,
                "cancel",
                reason=payload.reason,
            )

    return app


app = create_app()
