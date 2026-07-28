# D3319 Healthcare AI Platform

AI 판단이 실제 의료 행위로 전환되는 전 과정을 통제하는 **실행 거버넌스
(Execution Governance)** 플랫폼입니다. 핵심 원칙은 "판단과 실행의 분리" —
AI 위험 계산 엔진은 개입을 *제안*할 뿐이며, 실행은 거버넌스 게이트가 발급하는
실행 토큰으로만 이루어지고 고위험 건은 전문가 승인이 기술적으로 강제됩니다
(Human-in-Control). 모든 판단·권한·승인·실행은 해시로 연결된 Evidence Chain에
기록됩니다.

## 아키텍처

```
d3319-healthcare-ai/
├── README.md               # 플랫폼 아키텍처 및 개요 문서
├── .gitignore              # 불필요한 파일 제외 설정
├── demo/                   # HIRA AI 윤리 거버넌스 인터랙티브 데모 레이어
│   └── index.html          # 단일 웹 데모 파일 (브라우저에서 바로 실행)
│
├── src/                    # 메인 소스 코드 디렉토리
│   ├── api/                # API 게이트웨이 및 라우팅 레이어
│   │   └── v1/             # 프레임워크 비종속 dict 입출력 핸들러 (ApiV1)
│   │
│   ├── core/               # 플랫폼 핵심 엔진 레이어
│   │   ├── config.py       # 환경 설정 및 시스템 거버넌스 규칙 (위험 등급 경계 등)
│   │   └── security.py     # 에지 신뢰성 및 보안 토큰 관리 (실행 토큰 발급·검증·회수)
│   │
│   ├── engine/             # 핵심: AI 위험 계산 엔진 (AI Risk Calculation Engine)
│   │   ├── inference.py    # 멀티모달 생체 데이터 기반 위험 추론 (해석 가능한 기여도 산출)
│   │   ├── predictors.py   # 급성 위험 상태 감지 (빈맥·저산소증 등 등록형 감지기)
│   │   └── trigger.py      # 자동 개입 트리거(Emergency Intervention Trigger) 생성
│   │
│   ├── ingestion/          # 실시간 멀티모달 바이오시그널 수집 레이어
│   │   ├── iot_wearable.py # IoT 웨어러블 데이터 정규화·정렬 (필드 별칭, 단위 변환)
│   │   └── streaming.py    # 시간 창 기반 실시간 스트리밍 동기화 큐
│   │
│   └── workflows/          # 폐루프 워크플로우 통제 레이어 (Closed-Loop Action Control)
│       ├── controller.py   # 수집 → 위험 계산 → 개입 통제 파이프라인 오케스트레이터
│       └── governance.py   # Evidence Chain(해시 원장) + 거버넌스 게이트 + Kill-switch
│
├── models/                 # AI 학습 모델 아티팩트 및 가중치 관리
│   └── checkpoints/        # (가중치 파일은 .gitignore로 커밋 제외)
│
└── tests/                  # 시스템 무결성 검증 테스트 (표준 라이브러리 unittest)
    ├── test_engine.py      # 위험 계산·트리거·거버넌스 게이트·토큰 검증
    └── test_ingestion.py   # 데이터 정규화·스트리밍 큐 검증
```

## 폐루프 한 사이클

```
IoT 페이로드 → 정규화 → 동기화 큐 → 위험 추론 + 급성 소견 감지
  → 개입 트리거 생성 → 거버넌스 게이트
      ├─ LOW/MEDIUM : 실행 토큰 발급 → EXECUTE (+표본감사)
      ├─ HIGH       : HOLD → 전문가 승인 시에만 토큰 발급 (Human-in-Control)
      └─ Kill-switch: 전 토큰 회수 + 게이트 잠금 → BLOCKED
  → 전 과정 Evidence Chain 기록 (사후 변조 시 verify() 실패)
```

## 실행

외부 의존성이 없습니다 (Python 3.11+ 표준 라이브러리만 사용).

```bash
# 테스트
python3 -m unittest discover -s tests -v

# 사용 예
python3 -c "
from src.api.v1 import ApiV1
api = ApiV1()
api.ingest({'device_id': 'band-01', 'payload': {'hr': 170, 'spo2': 85}})
print(api.run_cycle())   # HIGH → HOLD (전문가 승인 대기)
"
```

## HIRA 데모

`demo/index.html`을 브라우저에서 열면 HIRA AI 윤리 원칙 실행 거버넌스
인터랙티브 데모(급여심사 시뮬레이터, Evidence Chain, PoC 3 일치성 검증,
특허 매핑 매트릭스)를 볼 수 있습니다. 화면의 모든 데이터는 가상입니다.
