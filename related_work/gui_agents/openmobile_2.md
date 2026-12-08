# OpenMobile-2: Building Versatile Mobile Agents with Scalable Environments and App-Native Tools

- 원문: [논문 본문](https://arxiv.org/html/2610.14157v1)
- 읽은 판본: arXiv:2610.14157v1, 2026-10-09
- 분류: 환경 확장·SFT/RL·GUI+앱 도구
- 정리일: 2026-12-06

## Summary

다양한 실행 환경과 공개 학습 데이터를 구축하고 GUI와 앱 도구를 섞어 사용하는 모바일 에이전트를 학습한다. 9B/27B 계열을 평가하며, 환경 자체는 benchmarks/mobilegym_plus_plus.md에 별도로 정리했다.

## Motivation

공개 에이전트의 성능 제약이 모델 크기뿐 아니라 제한된 앱과 비공개 상호작용 데이터에서 온다고 본다. 기능이 명확한 app-native tool이 GUI를 보완할 수 있는지도 검증한다.

## Problem

성공이 검증된 다양하고 긴 궤적을 수집하고, 학습에서 보지 못한 앱·도구·실기기로 정책을 일반화해야 한다.

## Challenges

공개 앱 탐색은 비싸고 성공 궤적에는 반복·무의미 행동이 섞인다. GUI와 tool의 장점이 다르므로 사용할 시점을 학습해야 하며, 환경 다양성 효과와 단순 데이터 수 증가를 분리해야 한다.

## Solutions

앱 상태–행동 그래프의 전역·지역 구조를 이용해 Gemini-3.1-Pro-Preview가 지시와 궤적을 생성한다. emulator에서는 VLM judge, simulator에서는 programmatic verifier로 성공을 선별한다. 11.6K 시연 중 1.7K는 hybrid이며 실행 가능한 RL task는 2K 이상이다. 5 epoch SFT 후 hybrid checkpoint에서 512개 task로 RL한다. GUI-only 관측은 raw pixels이며 tool은 선택된 앱 비즈니스 연산을 추가한다.

## Evaluation

§4–5를 검토했다. 27B AndroidWorld 67.1→79.9%, MobileWorld 50.4%, SPA-Bench L3 31.9→59.6%를 보고한다. 마지막 값은 real-device L3 조건이다. MobileWorld의 학습에 없던 MCP 조건에서 hybrid SFT는 27B 45.0%, GUI-only SFT 35.0%다. 앱 다양성은 2K 고정 궤적 예산으로 분석한다. RL의 이득은 학습 환경과 가까운 과제에 집중되며 모든 benchmark에 동일하게 나타나지 않는다. 프로젝트에서는 tool의 추가 정보와 제어 권한을 분리한 비교가 필요하다.

