"""API v1 — 프레임워크 비종속 핸들러.

FastAPI/Flask 등 실제 게이트웨이에 바인딩하기 전 단계의 순수 함수
핸들러를 제공한다. 각 핸들러는 dict 입출력만 사용한다.
"""
from src.api.v1.routes import ApiV1  # noqa: F401
