"""급성 위험 상태 감지 모델 실행 파트.

연속 스코어와 별개로, 즉각 개입이 필요한 급성 상태(빈맥·저산소증 등)를
임계 규칙으로 감지한다. 실제 학습 모델(models/checkpoints)로 교체될 수
있도록 감지기는 (이름, 판정 함수, 심각도) 목록으로 등록형 구조를 가진다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

SEVERITY_WARNING = "WARNING"
SEVERITY_CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str        # WARNING | CRITICAL
    signal: str
    value: float
    message: str


@dataclass(frozen=True)
class _Detector:
    code: str
    signal: str
    severity: str
    predicate: Callable[[float], bool]
    message: str


_DETECTORS: tuple[_Detector, ...] = (
    _Detector("TACHYCARDIA", "heart_rate", SEVERITY_WARNING,
              lambda v: v > 120, "빈맥 — 심박수 120bpm 초과"),
    _Detector("SEVERE_TACHYCARDIA", "heart_rate", SEVERITY_CRITICAL,
              lambda v: v > 150, "중증 빈맥 — 심박수 150bpm 초과"),
    _Detector("BRADYCARDIA", "heart_rate", SEVERITY_CRITICAL,
              lambda v: v < 45, "서맥 — 심박수 45bpm 미만"),
    _Detector("HYPOXIA", "spo2", SEVERITY_CRITICAL,
              lambda v: v < 90, "저산소증 — SpO2 90% 미만"),
    _Detector("HYPERTENSIVE_CRISIS", "systolic_bp", SEVERITY_CRITICAL,
              lambda v: v > 180, "고혈압 위기 — 수축기 혈압 180mmHg 초과"),
    _Detector("HYPOTENSION", "systolic_bp", SEVERITY_WARNING,
              lambda v: v < 80, "저혈압 — 수축기 혈압 80mmHg 미만"),
    _Detector("HIGH_FEVER", "temperature", SEVERITY_WARNING,
              lambda v: v > 39.0, "고열 — 체온 39.0°C 초과"),
    _Detector("BRADYPNEA", "respiratory_rate", SEVERITY_CRITICAL,
              lambda v: v < 8, "호흡 저하 — 분당 호흡수 8회 미만"),
)


def detect_acute_states(snapshot: dict[str, float]) -> list[Finding]:
    """스냅숏에서 급성 위험 소견을 모두 감지해 반환한다."""
    findings: list[Finding] = []
    for det in _DETECTORS:
        value = snapshot.get(det.signal)
        if value is None:
            continue
        if det.predicate(float(value)):
            findings.append(
                Finding(det.code, det.severity, det.signal, float(value), det.message)
            )
    return findings


def has_critical(findings: list[Finding]) -> bool:
    return any(f.severity == SEVERITY_CRITICAL for f in findings)
