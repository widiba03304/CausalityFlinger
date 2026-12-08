# MobileGym: A Verifiable and Highly Parallel Simulation Platform for Mobile GUI Agent Research

- 원문: [논문 본문](https://arxiv.org/html/2605.26114v3)
- 읽은 판본: arXiv:2605.26114v3, 2026-09-23
- 분류: 브라우저 모바일 시뮬레이터·검증 가능 RL
- 정리일: 2026-12-06

## Summary

Android와 유사한 상호작용을 브라우저에 구현한 경량 환경이다. 28개 앱, 416개 task template(학습 160/평가 256)을 제공하고 JSON 상태로 초기화·분기·성공 및 부작용을 결정적으로 검사한다.

## Motivation

실제 상용 앱은 서버 상태를 읽거나 되돌리기 어렵고 대량 병렬 RL에 비싸다. 에이전트가 보는 화면과 행동 의미를 유지하면서 연구자가 상태를 완전히 제어하려 한다.

## Problem

재현 가능한 초기 상태, 정답 판정, 동일 상태의 병렬 rollout, 실패의 안전한 복원을 하나의 플랫폼으로 제공해야 한다.

## Challenges

상용 백엔드를 복제하지 않고도 의미 있는 업무 깊이와 앱 간 전달을 구현해야 한다. 질의 답변의 자유 텍스트 판정과 목표 외 변경도 신뢰성 있게 처리해야 한다.

## Solutions

World Data, 에피소드별 Runtime Overlay, OS Runtime을 분리한다. 선언적 화면 상태 기계와 Playwright 기반 17개 행동을 사용하며 에이전트에는 screenshot만 노출한다. query는 typed AnswerSheet 폼으로 제출한다. SR 외 Progress, False Complete, Overdue Termination, Unexpected Side Effects를 측정한다. 전체 JSON 상태는 평가기 권한이며 이를 관측으로 주는 것은 별도 정보 조건이다.

## Evaluation

§3–5를 검토했다. 9개 모델의 평가 SR은 9.4–58.8%; Qwen3-VL-4B의 GRPO 후 9.4→22.2%다. 95.1% sim-to-real gain retention은 학습 전후 simulator 결과로 고른 59개 signal task 부분집합의 수치다(실기기 32.2→72.9%, 시뮬레이터 33.9→76.7%). 전체 256개 실기기 검증으로 일반화할 수 없다. 모델별 반복 횟수도 공개 모델 4회/일부 API 모델 1회로 다르다. 실제 Android input/compositor 스택, 서버 지연·정책·추천 변화는 재현하지 않는다.

