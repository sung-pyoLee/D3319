"""실시간 멀티모달 데이터 스트리밍 검증."""
import unittest

from src.ingestion.iot_wearable import WearableAdapter, WearableReading
from src.ingestion.streaming import StreamQueue


class TestWearableAdapter(unittest.TestCase):
    def setUp(self):
        self.adapter = WearableAdapter()

    def test_alias_normalization(self):
        readings = self.adapter.normalize(
            "band-01", {"hr": 88, "spo2": 97, "sbp": 120, "rr": 14}
        )
        signals = {r.signal for r in readings}
        self.assertEqual(
            signals, {"heart_rate", "spo2", "systolic_bp", "respiratory_rate"}
        )

    def test_fahrenheit_converted_to_celsius(self):
        readings = self.adapter.normalize(
            "band-01", {"temp": 98.6, "temp_unit": "F"}
        )
        self.assertEqual(len(readings), 1)
        self.assertAlmostEqual(readings[0].value, 37.0, places=1)
        self.assertEqual(readings[0].unit, "C")

    def test_unknown_fields_ignored(self):
        readings = self.adapter.normalize(
            "band-01", {"hr": 70, "battery": 85, "firmware": "1.2.0"}
        )
        self.assertEqual([r.signal for r in readings], ["heart_rate"])

    def test_align_keeps_latest_per_signal(self):
        older = WearableReading("d", "heart_rate", 70.0, "bpm", timestamp=100.0)
        newer = WearableReading("d", "heart_rate", 95.0, "bpm", timestamp=200.0)
        snapshot = WearableAdapter.align([older, newer])
        self.assertEqual(snapshot, {"heart_rate": 95.0})


class TestStreamQueue(unittest.TestCase):
    def test_window_evicts_stale_readings(self):
        queue = StreamQueue(window_seconds=60.0)
        queue.push(WearableReading("d", "heart_rate", 70.0, "bpm", timestamp=0.0))
        queue.push(WearableReading("d", "spo2", 97.0, "%", timestamp=100.0))
        current = queue.window_readings(now=130.0)  # cutoff = 70.0
        self.assertEqual([r.signal for r in current], ["spo2"])
        self.assertEqual(len(queue), 1)

    def test_snapshot_returns_latest_values(self):
        queue = StreamQueue(window_seconds=60.0)
        queue.push_many([
            WearableReading("a", "heart_rate", 70.0, "bpm", timestamp=10.0),
            WearableReading("b", "heart_rate", 92.0, "bpm", timestamp=20.0),
            WearableReading("a", "spo2", 96.0, "%", timestamp=15.0),
        ])
        snapshot = queue.snapshot(now=30.0)
        self.assertEqual(snapshot, {"heart_rate": 92.0, "spo2": 96.0})

    def test_multi_device_merge_through_adapter(self):
        adapter = WearableAdapter()
        queue = StreamQueue(window_seconds=60.0)
        queue.push_many(adapter.normalize("band", {"hr": 80, "timestamp": 10.0}))
        queue.push_many(adapter.normalize("cuff", {"sbp": 130, "timestamp": 12.0}))
        snapshot = queue.snapshot(now=20.0)
        self.assertEqual(snapshot, {"heart_rate": 80.0, "systolic_bp": 130.0})


if __name__ == "__main__":
    unittest.main()
