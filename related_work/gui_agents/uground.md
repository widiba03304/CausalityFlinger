# Navigating the Digital World as Humans Do: Universal Visual Grounding for GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2410.05243v3)
- 읽은 판본: arXiv:2410.05243v3
- 분류: 범용 visual grounder·planner 분리
- 정리일: 2026-12-06

## Summary

UGround는 자연어로 지칭한 UI 요소를 screenshot 좌표로 변환하는 grounding 모델이다. SeeAct-V가 별도 MLLM planner의 행동 설명을 UGround에 전달한다.

## Motivation

HTML이나 accessibility tree가 불완전한 플랫폼에서도 동작하는 공통 관측 경로가 필요하다. 계획 모델의 발전과 grounding 능력을 독립적으로 활용하려 한다.

## Problem

플랫폼·해상도·지칭 방식이 달라져도 동일한 시각 grounding 모듈로 작고 다양한 요소를 찾아야 한다.

## Challenges

요소 이름만 있는 학습 데이터는 실제 planner가 만드는 외양·위치·기능 설명을 충분히 포괄하지 못한다. 작은 이미지 resize는 글자와 미세 요소를 소실시킨다.

## Solutions

웹의 DOM–화면 대응에서 visual/positional/functional referring expression을 대규모 합성하고 모바일 자료를 보완한다. 약 1.3M screenshot/10M 요소 규모를 사용한다. 원래 7B 계열은 AnyRes를 확장하고 pixel 좌표를 직접 예측한다. 개정판의 Qwen2-VL 기반 UGround-V1은 별도 모델이다. 실행 시 DOM은 사용하지 않지만 데이터 생성에는 구조 정보를 쓴다.

## Evaluation

§2–3과 표8을 검토했다. ScreenSpot grounding, AndroidControl/Mind2Web offline, AndroidWorld/Mind2Web-Live online을 구별해 평가한다. AndroidWorld에서 GPT-4o+원 UGround 32.8%, GPT-4o+UGround-V1-7B 44.0%다. 원 모델과 V1 수치를 섞지 않아야 한다. planner 지칭문을 추가한 ScreenSpot agent setting도 원래 지시의 standard setting과 다르다. 오류 분석에서 계획 오류가 주된 잔여 병목으로 나타나며 grounding 개선이 모든 task 실패를 해결하지는 않는다.

