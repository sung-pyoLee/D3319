"""AI 위험 계산 및 트리거 생성 검증."""
import unittest

from src.core.config import GovernanceRules
from src.core.security import TokenAuthority
from src.engine.inference import RiskInference
from src.engine.predictors import detect_acute_states, has_critical
from src.engine.trigger import TriggerFactory
from src.workflows.controller import ClosedLoopController
from src.workflows.governance import (
    DECISION_BLOCKED,
    DECISION_EXECUTE,
    DECISION_HOLD,
)

NORMAL_VITALS = {
    "heart_rate": 72.0,
    "spo2": 98.0,
    "systolic_bp": 118.0,
    "respiratory_rate": 16.0,
    "temperature": 36.6,
}
CRITICAL_VITALS = {
    "heart_rate": 165.0,   # 중증 빈맥
    "spo2": 84.0,          # 저산소증
    "systolic_bp": 190.0,  # 고혈압 위기
    "respiratory_rate": 28.0,
    "temperature": 39.4,
}


class TestRiskInference(unittest.TestCase):
    def test_normal_vitals_score_low(self):
        result = RiskInference().assess(NORMAL_VITALS)
        self.assertEqual(result.level, "LOW")
        self.assertEqual(result.score, 0.0)
        self.assertEqual(result.missing_signals, ())

    def test_critical_vitals_score_high(self):
        result = RiskInference().assess(CRITICAL_VITALS)
        self.assertEqual(result.level, "HIGH")
        self.assertGreaterEqual(result.score, GovernanceRules().high_risk_min)

    def test_contributions_are_explainable(self):
        result = RiskInference().assess(CRITICAL_VITALS)
        self.assertGreater(result.contributions["spo2"], 0.0)
        explained = result.explain()
        self.assertIn("contributions", explained)
        self.assertEqual(explained["level"], "HIGH")

    def test_missing_signals_reported(self):
        result = RiskInference().assess({"heart_rate": 72.0})
        self.assertIn("spo2", result.missing_signals)


class TestPredictors(unittest.TestCase):
    def test_no_findings_on_normal_vitals(self):
        self.assertEqual(detect_acute_states(NORMAL_VITALS), [])

    def test_critical_findings_detected(self):
        findings = detect_acute_states(CRITICAL_VITALS)
        codes = {f.code for f in findings}
        self.assertIn("HYPOXIA", codes)
        self.assertIn("HYPERTENSIVE_CRISIS", codes)
        self.assertTrue(has_critical(findings))


class TestTriggerAndGovernance(unittest.TestCase):
    def test_low_risk_executes_without_human(self):
        controller = ClosedLoopController()
        controller.ingest("dev-1", dict(NORMAL_VITALS))
        result = controller.run_cycle()
        self.assertEqual(result.decision.decision, DECISION_EXECUTE)
        self.assertFalse(result.trigger.requires_human_approval)
        self.assertIsNotNone(result.decision.token)
        self.assertTrue(controller.authority.verify(result.decision.token))

    def test_high_risk_holds_until_human_approval(self):
        controller = ClosedLoopController()
        controller.ingest("dev-1", dict(CRITICAL_VITALS))
        result = controller.run_cycle()
        self.assertEqual(result.trigger.level, "HIGH")
        self.assertEqual(result.decision.decision, DECISION_HOLD)
        self.assertIsNone(result.decision.token)
        # 전문가 승인 후에만 실행 토큰 발급 (Human-in-Control)
        approved = controller.gate.approve(result.trigger.trigger_id, "dr.kim")
        self.assertEqual(approved.decision, DECISION_EXECUTE)
        self.assertTrue(controller.authority.verify(approved.token))
        self.assertTrue(controller.chain.verify())

    def test_rejection_blocks_execution(self):
        controller = ClosedLoopController()
        controller.ingest("dev-1", dict(CRITICAL_VITALS))
        result = controller.run_cycle()
        rejected = controller.gate.reject(
            result.trigger.trigger_id, "dr.kim", "추가 검사 필요"
        )
        self.assertEqual(rejected.decision, DECISION_BLOCKED)
        self.assertIsNone(rejected.token)

    def test_critical_finding_escalates_medium_score(self):
        # 스코어는 낮지만 급성 소견(서맥)이 있으면 HIGH로 상향
        inference = RiskInference()
        vitals = dict(NORMAL_VITALS, heart_rate=44.0)
        assessment = inference.assess(vitals)
        findings = detect_acute_states(vitals)
        trigger = TriggerFactory().build(assessment, findings)
        self.assertEqual(trigger.level, "HIGH")
        self.assertTrue(trigger.requires_human_approval)

    def test_kill_switch_revokes_and_blocks(self):
        controller = ClosedLoopController()
        controller.ingest("dev-1", dict(NORMAL_VITALS))
        first = controller.run_cycle()
        self.assertEqual(first.decision.decision, DECISION_EXECUTE)
        controller.gate.kill_switch("operator", "drill")
        # 기존 토큰은 회수되어 검증 실패
        self.assertFalse(controller.authority.verify(first.decision.token))
        # 이후 모든 트리거는 차단
        second = controller.run_cycle()
        self.assertEqual(second.decision.decision, DECISION_BLOCKED)
        self.assertTrue(controller.chain.verify())


class TestTokenAuthority(unittest.TestCase):
    def test_expired_token_fails_verification(self):
        authority = TokenAuthority("secret")
        token = authority.issue("t-1", "notify", "gate", ttl=-1)
        self.assertFalse(authority.verify(token))

    def test_scope_mismatch_fails(self):
        authority = TokenAuthority("secret")
        token = authority.issue("t-1", "notify", "gate")
        self.assertTrue(authority.verify(token, scope="notify"))
        self.assertFalse(authority.verify(token, scope="dispense"))


if __name__ == "__main__":
    unittest.main()
