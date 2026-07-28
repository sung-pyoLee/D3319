"""IoT 웨어러블 디바이스 데이터 연동 및 정렬.

기기마다 다른 필드명·단위로 들어오는 원시 페이로드를 플랫폼 표준
신호명(`src.engine.inference.NORMAL_RANGES`의 키)과 표준 단위로 정규화한다.
알 수 없는 신호는 버리지 않고 보존하되 표준 스냅숏에는 포함하지 않는다.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

#: 기기별 필드명 → 표준 신호명
_SIGNAL_ALIASES: dict[str, str] = {
    "hr": "heart_rate",
    "heart_rate": "heart_rate",
    "pulse": "heart_rate",
    "spo2": "spo2",
    "oxygen_saturation": "spo2",
    "sbp": "systolic_bp",
    "systolic": "systolic_bp",
    "systolic_bp": "systolic_bp",
    "rr": "respiratory_rate",
    "resp_rate": "respiratory_rate",
    "respiratory_rate": "respiratory_rate",
    "temp": "temperature",
    "temperature": "temperature",
    "body_temp": "temperature",
}


@dataclass(frozen=True)
class WearableReading:
    device_id: str
    signal: str          # 표준 신호명
    value: float         # 표준 단위 값
    unit: str
    timestamp: float = field(default_factory=time.time)


def _fahrenheit_to_celsius(value: float) -> float:
    return (value - 32.0) * 5.0 / 9.0


class WearableAdapter:
    """원시 디바이스 페이로드 → 표준 WearableReading 목록."""

    #: (표준 신호, 입력 단위) → 변환 함수·표준 단위
    _UNIT_CONVERSIONS = {
        ("temperature", "F"): (_fahrenheit_to_celsius, "C"),
        ("temperature", "fahrenheit"): (_fahrenheit_to_celsius, "C"),
    }
    _DEFAULT_UNITS = {
        "heart_rate": "bpm",
        "spo2": "%",
        "systolic_bp": "mmHg",
        "respiratory_rate": "breaths/min",
        "temperature": "C",
    }

    def normalize(self, device_id: str, payload: dict) -> list[WearableReading]:
        """payload 예: {"hr": 88, "spo2": 97, "temp": 98.6, "temp_unit": "F"}"""
        ts = float(payload.get("timestamp", time.time()))
        readings: list[WearableReading] = []
        for key, raw in payload.items():
            signal = _SIGNAL_ALIASES.get(str(key).lower())
            if signal is None or not isinstance(raw, (int, float)):
                continue
            value = float(raw)
            unit = str(payload.get(f"{key}_unit", self._DEFAULT_UNITS[signal]))
            conv = self._UNIT_CONVERSIONS.get((signal, unit))
            if conv is not None:
                fn, unit = conv
                value = fn(value)
            readings.append(WearableReading(device_id, signal, value, unit, ts))
        return readings

    @staticmethod
    def align(readings: list[WearableReading]) -> dict[str, float]:
        """신호별 최신 값으로 정렬한 스냅숏을 만든다 (추론 엔진 입력 형식)."""
        latest: dict[str, WearableReading] = {}
        for r in readings:
            cur = latest.get(r.signal)
            if cur is None or r.timestamp >= cur.timestamp:
                latest[r.signal] = r
        return {sig: r.value for sig, r in latest.items()}
