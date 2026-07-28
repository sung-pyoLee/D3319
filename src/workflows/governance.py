"""Edge Trust 및 데이터 트래킹 거버넌스 제어.

두 가지를 제공한다.

1. EvidenceChain — 판단·권한·승인·실행·결과를 해시로 연결한 append-only
   원장. 어떤 블록이든 사후 변조되면 verify()가 실패한다.
2. GovernanceGate — 개입 트리거에 대한 실행 결정 지점. HIGH 등급은
   자동처리를 보류(HOLD)하고 전문가 승인 시에만 실행 토큰을 발급한다.
   Kill-switch 발동 시 모든 토큰을 회수하고 게이트를 잠근다.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field

from src.core.config import GovernanceRules
from src.core.security import ExecutionToken, TokenAuthority
from src.engine.trigger import InterventionTrigger

DECISION_EXECUTE = "EXECUTE"
DECISION_HOLD = "HOLD"
DECISION_BLOCKED = "BLOCKED"

_GENESIS_HASH = "0" * 64


@dataclass(frozen=True)
class EvidenceBlock:
    index: int
    timestamp: float
    actor: str
    action: str
    payload: dict
    prev_hash: str
    block_hash: str = ""

    def compute_hash(self) -> str:
        body = json.dumps(
            {
                "index": self.index,
                "timestamp": self.timestamp,
                "actor": self.actor,
                "action": self.action,
                "payload": self.payload,
                "prev_hash": self.prev_hash,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(body.encode()).hexdigest()


class EvidenceChain:
    """해시 연결 append-only 증거 원장."""

    def __init__(self) -> None:
        self._blocks: list[EvidenceBlock] = []

    def append(self, actor: str, action: str, payload: dict) -> EvidenceBlock:
        prev = self._blocks[-1].block_hash if self._blocks else _GENESIS_HASH
        block = EvidenceBlock(
            index=len(self._blocks),
            timestamp=time.time(),
            actor=actor,
            action=action,
            payload=payload,
            prev_hash=prev,
        )
        block = EvidenceBlock(
            **{**block.__dict__, "block_hash": block.compute_hash()}
        )
        self._blocks.append(block)
        return block

    def verify(self) -> bool:
        prev = _GENESIS_HASH
        for block in self._blocks:
            if block.prev_hash != prev or block.compute_hash() != block.block_hash:
                return False
            prev = block.block_hash
        return True

    @property
    def blocks(self) -> tuple[EvidenceBlock, ...]:
        return tuple(self._blocks)

    def __len__(self) -> int:
        return len(self._blocks)


@dataclass(frozen=True)
class GateDecision:
    decision: str                     # EXECUTE | HOLD | BLOCKED
    trigger: InterventionTrigger
    token: ExecutionToken | None = None
    reason: str = ""


class GovernanceGate:
    """트리거 → 실행 결정. 판단(엔진)과 실행(토큰)의 분리 지점."""

    def __init__(
        self,
        authority: TokenAuthority,
        chain: EvidenceChain,
        rules: GovernanceRules | None = None,
    ) -> None:
        self._authority = authority
        self._chain = chain
        self._rules = rules or GovernanceRules()
        self._pending: dict[str, InterventionTrigger] = {}
        self._killed = False

    def evaluate(self, trigger: InterventionTrigger) -> GateDecision:
        self._chain.append("governance_gate", "trigger_received", trigger.summary())
        if self._killed:
            self._chain.append(
                "governance_gate", "blocked_by_kill_switch",
                {"trigger_id": trigger.trigger_id},
            )
            return GateDecision(DECISION_BLOCKED, trigger, reason="kill-switch engaged")
        if trigger.requires_human_approval:
            self._pending[trigger.trigger_id] = trigger
            self._chain.append(
                "governance_gate", "hold_pending_human_approval",
                {"trigger_id": trigger.trigger_id, "level": trigger.level},
            )
            return GateDecision(
                DECISION_HOLD, trigger, reason="human approval required (HIGH)"
            )
        token = self._authority.issue(
            subject=trigger.trigger_id,
            scope=",".join(trigger.actions),
            issued_by="policy_gate",
        )
        self._chain.append(
            "governance_gate", "token_issued",
            {"trigger_id": trigger.trigger_id, "token_id": token.token_id,
             "issued_by": "policy_gate"},
        )
        return GateDecision(DECISION_EXECUTE, trigger, token=token)

    def approve(self, trigger_id: str, approver: str) -> GateDecision:
        """전문가 승인 — 보류 중인 트리거에 실행 토큰을 발급한다."""
        trigger = self._pending.pop(trigger_id, None)
        if trigger is None:
            raise KeyError(f"no pending trigger: {trigger_id}")
        token = self._authority.issue(
            subject=trigger.trigger_id,
            scope=",".join(trigger.actions),
            issued_by=approver,
        )
        self._chain.append(
            "human_expert", "approved",
            {"trigger_id": trigger_id, "approver": approver,
             "token_id": token.token_id},
        )
        return GateDecision(DECISION_EXECUTE, trigger, token=token)

    def reject(self, trigger_id: str, approver: str, reason: str) -> GateDecision:
        """전문가 거부 — 트리거는 영구히 실행되지 않는다."""
        trigger = self._pending.pop(trigger_id, None)
        if trigger is None:
            raise KeyError(f"no pending trigger: {trigger_id}")
        self._chain.append(
            "human_expert", "rejected",
            {"trigger_id": trigger_id, "approver": approver, "reason": reason},
        )
        return GateDecision(DECISION_BLOCKED, trigger, reason=reason)

    def kill_switch(self, operator: str, reason: str) -> int:
        """비상 차단: 전체 토큰 회수 + 게이트 잠금. 회수 토큰 수를 반환."""
        revoked = self._authority.revoke_all()
        self._killed = True
        self._pending.clear()
        self._chain.append(
            "kill_switch", "engaged",
            {"operator": operator, "reason": reason, "tokens_revoked": revoked},
        )
        return revoked

    @property
    def pending_triggers(self) -> tuple[str, ...]:
        return tuple(self._pending.keys())
