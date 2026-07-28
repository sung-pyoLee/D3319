"""API v1 라우팅 핸들러 (프레임워크 비종속)."""
from __future__ import annotations

from src.workflows.controller import ClosedLoopController


class ApiV1:
    """dict 입출력 기반 핸들러 모음. HTTP 프레임워크에 그대로 바인딩 가능."""

    def __init__(self, controller: ClosedLoopController | None = None) -> None:
        self.controller = controller or ClosedLoopController()

    def health(self) -> dict:
        return {
            "status": "ok",
            "env": self.controller.settings.env,
            "evidence_blocks": len(self.controller.chain),
            "pending_approvals": list(self.controller.gate.pending_triggers),
        }

    def ingest(self, body: dict) -> dict:
        """POST /v1/ingest — {"device_id": ..., "payload": {...}}"""
        device_id = body.get("device_id")
        payload = body.get("payload")
        if not device_id or not isinstance(payload, dict):
            return {"error": "device_id and payload are required", "status": 400}
        accepted = self.controller.ingest(str(device_id), payload)
        return {"accepted_readings": accepted, "status": 202}

    def run_cycle(self) -> dict:
        """POST /v1/cycle — 폐루프 한 사이클 실행."""
        result = self.controller.run_cycle()
        return {
            "risk": result.assessment.explain(),
            "findings": [f.code for f in result.findings],
            "trigger": result.trigger.summary(),
            "decision": result.decision.decision,
            "reason": result.decision.reason,
            "status": 200,
        }

    def approve(self, body: dict) -> dict:
        """POST /v1/approve — {"trigger_id": ..., "approver": ...}"""
        try:
            decision = self.controller.gate.approve(
                str(body["trigger_id"]), str(body["approver"])
            )
        except KeyError as exc:
            return {"error": str(exc), "status": 404}
        return {
            "decision": decision.decision,
            "token_id": decision.token.token_id if decision.token else None,
            "status": 200,
        }

    def kill_switch(self, body: dict) -> dict:
        """POST /v1/kill-switch — {"operator": ..., "reason": ...}"""
        revoked = self.controller.gate.kill_switch(
            str(body.get("operator", "unknown")), str(body.get("reason", ""))
        )
        return {"tokens_revoked": revoked, "status": 200}
