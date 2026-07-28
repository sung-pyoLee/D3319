"""멀티모달 생체 데이터 기반 위험 추론 로직.

웨어러블·IoT에서 수집한 바이오시그널 스냅숏(신호명 → 값)을 입력받아
0~100 위험 스코어와 신호별 기여도를 산출한다. 스코어는 정상 범위로부터의
정규화된 편차에 신호별 가중치를 곱해 합산하는 해석 가능한 방식으로,
산출 근거(기여도)가 그대로 Evidence Chain에 기록될 수 있게 한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: 신호별 정상 범위 (min, max)
NORMAL_RANGES: dict[str, tuple[float, float]] = {
    "heart_rate": (60.0, 100.0),       # bpm
    "spo2": (95.0, 100.0),             # %
    "systolic_bp": (90.0, 140.0),      # mmHg
    "respiratory_rate": (12.0, 20.0),  # breaths/min
    "temperature": (36.1, 37.8),       # °C
}

#: 신호별 위험 가중치 (합계 1.0)
WEIGHTS: dict[str, float] = {
    "heart_rate": 0.25,
    "spo2": 0.30,
    "systolic_bp": 0.20,
    "respiratory_rate": 0.15,
    "temperature": 0.10,
}

#: 정상 범위 폭 대비 편차가 이 배수에 도달하면 해당 신호는 최대 위험(1.0)
_SATURATION = 1.5


@dataclass(frozen=True)
class RiskAssessment:
    score: float                     # 0~100
    level: str                       # LOW / MEDIUM / HIGH (규칙은 GovernanceRules가 결정)
    contributions: dict[str, float] = field(default_factory=dict)
    missing_signals: tuple[str, ...] = ()

    def explain(self) -> dict:
        """Evidence Chain에 기록할 산출 근거."""
        return {
            "score": round(self.score, 1),
            "level": self.level,
            "contributions": {k: round(v, 3) for k, v in self.contributions.items()},
            "missing_signals": list(self.missing_signals),
        }


class RiskInference:
    """정상 범위 편차 기반의 해석 가능한 위험 추론기."""

    def __init__(self, level_for=None) -> None:
        # level_for: score(float) -> str. 미지정 시 GovernanceRules 기본값 사용.
        if level_for is None:
            from src.core.config import GovernanceRules

            level_for = GovernanceRules().level_for
        self._level_for = level_for

    @staticmethod
    def _deviation(signal: str, value: float) -> float:
        lo, hi = NORMAL_RANGES[signal]
        width = hi - lo
        if lo <= value <= hi:
            return 0.0
        dist = (lo - value) if value < lo else (value - hi)
        return min(dist / (width * _SATURATION), 1.0)

    def assess(self, snapshot: dict[str, float]) -> RiskAssessment:
        contributions: dict[str, float] = {}
        missing: list[str] = []
        total = 0.0
        for signal, weight in WEIGHTS.items():
            if signal not in snapshot:
                missing.append(signal)
                continue
            dev = self._deviation(signal, float(snapshot[signal]))
            contribution = dev * weight
            contributions[signal] = contribution
            total += contribution
        score = min(total * 100.0 / sum(WEIGHTS.values()), 100.0)
        return RiskAssessment(
            score=score,
            level=self._level_for(score),
            contributions=contributions,
            missing_signals=tuple(missing),
        )
