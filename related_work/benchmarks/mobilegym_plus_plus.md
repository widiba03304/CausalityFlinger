# MobileGym++ Bench (OpenMobile-2)

- 원문: [논문 본문](https://arxiv.org/html/2610.14157v1)
- 읽은 판본: arXiv:2610.14157v1, 2026-10-09
- 분류: 상용 앱 시뮬레이션·GUI/API 대조 평가
- 정리일: 2026-12-06

## Summary

OpenMobile-2 논문이 제안한 MobileGym++ 환경과 평가 집합이다. MobileGym에 상용 앱 모사 35개를 새로 더해 총 63개 클라이언트를 구성하고, 215개 장기 업무를 동일한 상태·판정기로 GUI-only와 GUI+앱 도구 조건에서 평가한다.

## Motivation

공개 모바일 환경은 단순 시스템 앱에 편중되어 있고, 실제 상용 앱은 초기화·계정·서버 제약이 크다. 상용 업무 깊이를 늘리면서 GUI와 구조화 인터페이스의 기여를 통제해서 비교하려 한다.

## Problem

주문·예산·일정 같은 지속 상태를 가진 여러 앱을 묶고, 앱을 가로질러 찾은 값을 올바른 비즈니스 객체에 기록했는지 검사해야 한다.

## Challenges

화면만 닮은 얕은 복제는 실제 업무 능력을 측정하기 어렵다. 앱 도구를 추가하면 과제가 쉬워진 원인이 정보 증가인지 행동 단축인지 구분하기도 어렵다.

## Solutions

상태 스키마와 상호작용 그래프를 먼저 설계하고 사람의 실제 앱 비교·전이 재생으로 보정한다. clipboard/share/payment/media 전달을 구현한다. 50개 이상 앱에 300개 이상 app-native tool을 노출하되 GUI와 동일한 상태를 읽고 쓴다. 평가기는 실행 전후 business-state diff를 사용한다. 시스템 정보 추가와 행동 API 추가를 분리할 수 있는 실험 기반으로 관련성이 높다.

## Evaluation

§3–5를 검토했다. 215개는 single-app 109, two-app 74, three-app 27, four-app 5개다. 27B hybrid SFT는 hybrid 평가 57.7→65.6%; 학습된 도구 사용은 GUI 대비 +10.3pp와 평균 5.8단계 단축을 보고한다. 도구를 제공하기만 할 때의 효과는 작거나 불안정하다. 110개 이상 앱은 Android emulator까지 합친 학습 playground 규모이며 35개 신규 시뮬레이터 앱 또는 평가 앱 수와 구분해야 한다. 실제 Android 스택 측정에는 직접 사용할 수 없다.

