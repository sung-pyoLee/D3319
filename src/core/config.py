"""환경 설정 및 시스템 거버넌스 규칙.

위험도 등급 경계, 인간 개입(Human-in-Control) 강제 지점, Evidence Chain
필수 여부 등 플랫폼 전체가 공유하는 통제 정책을 한곳에서 정의한다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class GovernanceRules:
    """실행 거버넌스 통제 규칙.

    위험 스코어(0~100)를 3개 등급으로 나눈다.
      - score <  low_risk_max            → LOW    (자동처리 + 표본감사)
      - low_risk_max <= score < high_min → MEDIUM (다중 검증 후 조건부 실행)
      - score >= high_risk_min           → HIGH   (자동처리 보류, 전문가 승인 강제)
    """

    low_risk_max: int = 40
    high_risk_min: int = 75
    #: HIGH 등급에서 전문가 승인 없이 실행 토큰 발급 금지
    require_human_approval_on_high: bool = True
    #: 모든 판단·개입은 Evidence Chain 기록을 전제로 실행
    evidence_required: bool = True
    #: 급성 위험 소견(critical finding) 존재 시 무조건 HIGH로 상향
    escalate_on_critical_finding: bool = True

    def level_for(self, score: float) -> str:
        if score >= self.high_risk_min:
            return "HIGH"
        if score >= self.low_risk_max:
            return "MEDIUM"
        return "LOW"


@dataclass(frozen=True)
class Settings:
    """프로세스 환경 설정. 환경변수로 재정의할 수 있다."""

    env: str = "local"
    token_ttl_seconds: int = 300
    stream_window_seconds: float = 60.0
    token_secret: str = "d3319-dev-secret"  # 운영 환경에서는 반드시 환경변수로 주입
    rules: GovernanceRules = field(default_factory=GovernanceRules)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            env=os.getenv("D3319_ENV", cls.env),
            token_ttl_seconds=int(os.getenv("D3319_TOKEN_TTL", cls.token_ttl_seconds)),
            stream_window_seconds=float(
                os.getenv("D3319_STREAM_WINDOW", cls.stream_window_seconds)
            ),
            token_secret=os.getenv("D3319_TOKEN_SECRET", cls.token_secret),
        )
