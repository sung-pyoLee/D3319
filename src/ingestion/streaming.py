"""실시간 데이터 스트리밍 및 동기화 큐(Queue).

멀티 디바이스에서 비동기로 도착하는 판독값을 시간 창(window) 기준으로
보관·동기화한다. 스레드 안전하며, 창을 벗어난 오래된 판독값은 스냅숏
생성 시점에 자동으로 제거된다.
"""
from __future__ import annotations

import threading
import time
from collections import deque

from src.ingestion.iot_wearable import WearableAdapter, WearableReading


class StreamQueue:
    """시간 창 기반 동기화 큐."""

    def __init__(self, window_seconds: float = 60.0, maxlen: int = 10_000) -> None:
        self._window = window_seconds
        self._buf: deque[WearableReading] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def push(self, reading: WearableReading) -> None:
        with self._lock:
            self._buf.append(reading)

    def push_many(self, readings: list[WearableReading]) -> None:
        with self._lock:
            self._buf.extend(readings)

    def _evict_stale(self, now: float) -> None:
        cutoff = now - self._window
        while self._buf and self._buf[0].timestamp < cutoff:
            self._buf.popleft()

    def window_readings(self, now: float | None = None) -> list[WearableReading]:
        """현재 시간 창 안의 판독값 (오래된 항목은 제거)."""
        now = time.time() if now is None else now
        with self._lock:
            self._evict_stale(now)
            return list(self._buf)

    def snapshot(self, now: float | None = None) -> dict[str, float]:
        """추론 엔진에 넘길 신호별 최신 값 스냅숏."""
        return WearableAdapter.align(self.window_readings(now))

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)
