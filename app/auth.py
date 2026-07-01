from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header, HTTPException, status


@dataclass(frozen=True)
class Principal:
    workspace_id: str
    user_id: str
    actions: frozenset[str]

    def require_workspace(self, workspace_id: str) -> None:
        if self.workspace_id != workspace_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="workspace access denied",
            )

    def require_action(self, action: str) -> None:
        if action not in self.actions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"missing action: {action}",
            )


def get_principal(
    x_workspace_id: str = Header(..., alias="X-Workspace-Id"),
    x_user_id: str = Header(..., alias="X-User-Id"),
    x_actions: str = Header("", alias="X-Actions"),
) -> Principal:
    actions = frozenset(
        action.strip() for action in x_actions.split(",") if action.strip()
    )
    if not x_workspace_id or not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing auth headers",
        )
    return Principal(workspace_id=x_workspace_id, user_id=x_user_id, actions=actions)
