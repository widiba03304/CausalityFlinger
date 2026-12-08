# VenusBench-Mobile — A Challenging and User-Centric Benchmark for Mobile GUI Agents with Capability Diagnostics

- 원문: [논문 본문](https://arxiv.org/html/2604.06182v1)
- 읽은 판본: arXiv:2604.06182v1
- 분류: live Android · 사용자 의도/능력 분류 · 안정성
- 정리일: 2026-12-06

## Summary

27개 앱의 기본 149개 task와 20개 대표 task의 80개 추가 변형을 구축한다. 사용자 의도에 따른 task와 Perception/Understanding/Decision/Action/Memory(PUDAM) 분류로 성능을 분석한다.

## Motivation

앱 기능별 task와 전체 성공률만으로는 사용자가 원하는 협력·탐색·모호성 해결·중단 복구나 실패 원인을 충분히 드러내지 못한다.

## Problem

사용자 의도 중심의 복잡한 요청과 환경 변형에서 수행 능력·반복 안정성을 평가한다. 어떤 수준의 능력을 요구하는 task에서 실패하는지 본다.

## Challenges

GUI의 실시간 변화, 여러 화면 정보의 유지, 상충하는 요청, 정밀 그리기·실시간 행동이 어렵다. 하나의 task는 여러 능력을 동시에 요구하므로 분류별 성능을 원인 확정으로 해석하면 안 된다.

## Solutions

AndroidWorld를 확장해 7개 앱·noise injection·multi-round dialogue를 추가한다. 성공은 OS 상태 또는 semantic task의 MLLM judge로 검증한다. task마다 5개 능력과 난도를 주석화하고, 중국어·지시 표현·dark mode·tablet 변형을 만든다. 실행 비교는 screenshot 기반이며 일부 모델은 planner+UI-Venus grounder를 사용한다.

## Evaluation

§4, Tables 3–5 기준 최고 primary SR은 Gemini-3-Pro 계열 **36.9%**다. Stability Pass Rate는 **기본+네 변형 모두 성공**한 task 비율이며 최고 15%, 다수 0%다. 이를 각 변형에서의 개별 성공률이 모두 0이라는 뜻으로 읽으면 안 된다. 출력 token 비용과 wall-clock/입력 token 비용도 구분한다. PUDAM별 task 성공률은 유용한 진단이지만 독립 능력에 대한 인과 검증은 아니다.

프로젝트 연결: 시스템 근거가 perception·memory·동기화 중 어느 실패를 개선하는지 측정하는 taxonomy 참고다.

