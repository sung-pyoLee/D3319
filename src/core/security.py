"""에지 신뢰성 및 보안 토큰 관리.

실행 토큰(Execution Token)은 "AI 판단"과 "실제 실행"을 분리하는 장치다.
토큰 없이는 어떤 개입도 실행 계층에 전달되지 않으며, 토큰은 발급 주체·
범위·만료가 명시되고 언제든 회수(Kill-switch)할 수 있다.
"""
from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionToken:
    token_id: str
    subject: str      # 토큰을 요청한 주체 (예: trigger_id)
    scope: str        # 허용된 실행 범위 (예: "notify_care_team")
    issued_by: str    # 승인자 (전문가 또는 정책 게이트)
    issued_at: float
    expires_at: float
    signature: str


class TokenAuthority:
    """실행 토큰의 발급·검증·회수를 담당하는 단일 권한 지점."""

    def __init__(self, secret: str, default_ttl: float = 300.0) -> None:
        self._secret = secret.encode()
        self._default_ttl = default_ttl
        self._revoked: set[str] = set()
        self._issued: dict[str, ExecutionToken] = {}

    def _sign(self, token_id: str, subject: str, scope: str, expires_at: float) -> str:
        msg = f"{token_id}|{subject}|{scope}|{expires_at:.3f}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def issue(
        self, subject: str, scope: str, issued_by: str, ttl: float | None = None
    ) -> ExecutionToken:
        now = time.time()
        ttl = self._default_ttl if ttl is None else ttl
        token_id = uuid.uuid4().hex
        token = ExecutionToken(
            token_id=token_id,
            subject=subject,
            scope=scope,
            issued_by=issued_by,
            issued_at=now,
            expires_at=now + ttl,
            signature=self._sign(token_id, subject, scope, now + ttl),
        )
        self._issued[token_id] = token
        return token

    def verify(self, token: ExecutionToken, scope: str | None = None) -> bool:
        if token.token_id in self._revoked:
            return False
        if time.time() >= token.expires_at:
            return False
        if scope is not None and token.scope != scope:
            return False
        expected = self._sign(token.token_id, token.subject, token.scope, token.expires_at)
        return hmac.compare_digest(expected, token.signature)

    def revoke(self, token_id: str) -> None:
        self._revoked.add(token_id)

    def revoke_all(self) -> int:
        """Kill-switch: 발급된 모든 토큰을 즉시 회수한다."""
        count = len(self._issued)
        self._revoked.update(self._issued.keys())
        return count
