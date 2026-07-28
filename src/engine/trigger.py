"""자동 개입 트리거(Emergency Intervention Trigger) 생성 모듈.

위험 평가 결과와 급성 소견을 결합해 개입 트리거를 생성한다. 트리거는
"무엇을 할지"의 제안일 뿐이며, 실행 여부는 워크플로우 거버넌스 게이트가
실행 토큰 발급으로 결정한다(판단과 실행의 분리 — Human-in-Control).
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from src.core.config import GovernanceRules
from src.engine.inference import RiskAssessment
from src.engine.predictors import Finding, has_critical

#: 등급별 기본 개입 액션
_ACTIONS: dict[str, tuple[str, ...]] = {
    "LOW": ("log_observation",),
    "MEDIUM": ("notify_care_team", "increase_monitoring_frequency"),
    "HIGH": ("notify_care_team", "page_on_call_clinician", "hold_automated_action"),
}


@dataclass(frozen=True)
class InterventionTrigger:
    trigger_id: str
    level: str
    actions: tuple[str, ...]
    requires_human_approval: bool
    assessment: RiskAssessment
    findings: tuple[Finding, ...] = field(default_factory=tuple)
    created_at: float = field(default_factory=time.time)

    def summary(self) -> dict:
        return {
            "trigger_id": self.trigger_id,
            "level": self.level,
            "actions": list(self.actions),
            "requires_human_approval": self.requires_human_approval,
            "risk": self.assessment.explain(),
            "findings": [f.code for f in self.findings],
        }


class TriggerFactory:
    """거버넌스 규칙에 따라 개입 트리거를 생성한다."""

    def __init__(self, rules: GovernanceRules | None = None) -> None:
        self._rules = rules or GovernanceRules()

    def build(
        self, assessment: RiskAssessment, findings: list[Finding]
    ) -> InterventionTrigger:
        level = assessment.level
        if self._rules.escalate_on_critical_finding and has_critical(findings):
            level = "HIGH"
        requires_approval = (
            level == "HIGH" and self._rules.require_human_approval_on_high
        )
        return InterventionTrigger(
            trigger_id=uuid.uuid4().hex,
            level=level,
            actions=_ACTIONS[level],
            requires_human_approval=requires_approval,
            assessment=assessment,
            findings=tuple(findings),
        )
