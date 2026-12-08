# Ferret-UI Lite: Lessons from Building Small On-Device GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2509.26539v1)
- 읽은 판본: arXiv:2509.26539v1
- 분류: 3B 시각 실행 모델·합성 자료·zoom/RLVR
- 정리일: 2026-12-06

## Summary

3B 모델로 GUI grounding과 실제 navigation을 수행하도록 SFT와 검증 가능한 보상의 RL을 결합한다. 앞선 Ferret-UI 시리즈보다 자율 실행 평가까지 범위를 넓힌다.

## Motivation

작은 온디바이스 모델도 충분한 데이터·학습 설계로 큰 모델에 가까운 GUI 능력을 얻을 수 있는지 연구한다.

## Problem

다양한 공개 데이터와 합성 궤적을 일관된 행동 형식으로 학습하고 작은 요소의 정밀 위치 예측을 개선해야 한다.

## Challenges

정답 box 중심 하나를 엄격히 모방하면 실제로 유효한 클릭 위치를 과하게 제한한다. 작은 모델의 시각 해상도와 문맥 자원도 한계가 있다.

## Solutions

point 중심 annotation과 11개 function-call 행동으로 형식을 통일한다. offline/online 합성 navigation을 보완하고 AnyRes를 사용한다. grounding RL은 box 내부 모든 점에 보상하며 첫 예측 주변을 확대해 다시 예측하는 zoom-in을 학습한다. navigation은 행동 type/parameter reward를 사용한다.

## Evaluation

§2–4를 검토했다. ScreenSpot-V2 91.6%, Pro 53.3%, OSWorld-G 55.3%; AndroidControl offline Low 86.6%/High 68.9%를 보고한다. AndroidWorld는 5회 평균 task SR 28.0%로, 앞의 높은 grounding 점수와 성격이 다르다. 기본 모델은 내부 3B이므로 공개 Qwen 계열과 backbone 조건이 같지 않다. 온디바이스 모델이라는 목표와 실제 장치 전체 실행 지연·전력 검증의 범위도 별도로 살펴야 한다.

