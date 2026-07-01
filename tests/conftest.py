from __future__ import annotations

import sqlite3
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import apply_migrations
from app.main import create_app


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    apply_migrations(conn)
    conn.close()
    return path


@pytest.fixture()
def client(db_path: Path) -> Generator[TestClient, None, None]:
    app = create_app(f"sqlite:///{db_path}")
    with TestClient(app) as test_client:
        yield test_client


def auth(workspace_id: str = "wks_1", actions: str = "approval:read,approval:create,approval:decide,approval:cancel") -> dict[str, str]:
    return {
        "X-Workspace-Id": workspace_id,
        "X-User-Id": "usr_actor",
        "X-Actions": actions,
    }


def create_payload(title: str = "Instagram reel draft") -> dict:
    return {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": title,
        "description": "Needs final approval",
        "reviewerUserIds": ["usr_1", "usr_2"],
    }
