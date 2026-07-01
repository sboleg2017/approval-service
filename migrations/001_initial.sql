CREATE TABLE approval_requests (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN ('publication', 'scenario', 'edit', 'external')),
    source_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'canceled')),
    created_by TEXT NOT NULL,
    decided_by TEXT,
    decision_comment TEXT,
    decision_reason TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_at TEXT
);

CREATE INDEX idx_approval_requests_workspace_created
    ON approval_requests(workspace_id, created_at DESC);

CREATE TABLE approval_reviewers (
    request_id TEXT NOT NULL REFERENCES approval_requests(id) ON DELETE CASCADE,
    reviewer_user_id TEXT NOT NULL,
    PRIMARY KEY (request_id, reviewer_user_id)
);

CREATE TABLE idempotency_keys (
    workspace_id TEXT NOT NULL,
    key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    approval_request_id TEXT NOT NULL REFERENCES approval_requests(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (workspace_id, key)
);

CREATE TABLE audit_log (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    request_id TEXT NOT NULL REFERENCES approval_requests(id) ON DELETE CASCADE,
    actor_user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT NOT NULL,
    comment TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_log_request_created
    ON audit_log(request_id, created_at);

CREATE TABLE outbox_events (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TEXT
);

CREATE INDEX idx_outbox_events_unpublished
    ON outbox_events(published_at, created_at);
