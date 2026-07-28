"""데이터 수집 → 위험 계산 → 개입 통제 파이프라인.

폐루프(Closed-Loop) 한 사이클:

  IoT 페이로드 → 정규화(WearableAdapter) → 동기화 큐(StreamQueue)
  → 위험 추론(RiskInference) → 급성 소견(predictors)
  → 개입 트리거(TriggerFactory) → 거버넌스 게이트(GovernanceGate)
  → EXECUTE / HOLD / BLOCKED + Evidence Chain 기록
"""
from __future__ import annotations

from dataclasses import dataclass

from src.core.config import Settings
from src.core.security import TokenAuthority
from src.engine.inference import RiskAssessment, RiskInference
from src.engine.predictors import Finding, detect_acute_states
from src.engine.trigger import InterventionTrigger, TriggerFactory
from src.ingestion.iot_wearable import WearableAdapter
from src.ingestion.streaming import StreamQueue
from src.workflows.governance import EvidenceChain, GateDecision, GovernanceGate


@dataclass(frozen=True)
class CycleResult:
    snapshot: dict[str, float]
    assessment: RiskAssessment
    findings: tuple[Finding, ...]
    trigger: InterventionTrigger
    decision: GateDecision


class ClosedLoopController:
    """플랫폼 레이어들을 연결하는 오케스트레이터."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        rules = self.settings.rules
        self.adapter = WearableAdapter()
        self.queue = StreamQueue(window_seconds=self.settings.stream_window_seconds)
        self.inference = RiskInference(level_for=rules.level_for)
        self.trigger_factory = TriggerFactory(rules)
        self.authority = TokenAuthority(
            self.settings.token_secret, default_ttl=self.settings.token_ttl_seconds
        )
        self.chain = EvidenceChain()
        self.gate = GovernanceGate(self.authority, self.chain, rules)

    def ingest(self, device_id: str, payload: dict) -> int:
        """원시 페이로드를 정규화해 큐에 적재. 적재된 판독값 수를 반환."""
        readings = self.adapter.normalize(device_id, payload)
        self.queue.push_many(readings)
        return len(readings)

    def run_cycle(self) -> CycleResult:
        """현재 큐 스냅숏으로 폐루프 한 사이클을 수행한다."""
        snapshot = self.queue.snapshot()
        self.chain.append("ingestion", "snapshot_taken", {"signals": sorted(snapshot)})
        assessment = self.inference.assess(snapshot)
        self.chain.append("risk_engine", "assessed", assessment.explain())
        findings = detect_acute_states(snapshot)
        if findings:
            self.chain.append(
                "predictors", "acute_findings",
                {"findings": [f.code for f in findings]},
            )
        trigger = self.trigger_factory.build(assessment, findings)
        decision = self.gate.evaluate(trigger)
        return CycleResult(
            snapshot=snapshot,
            assessment=assessment,
            findings=tuple(findings),
            trigger=trigger,
            decision=decision,
        )
