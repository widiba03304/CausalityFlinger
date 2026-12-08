# ScreenSpot-Pro — GUI Grounding for Professional High-Resolution Computer Use

- 원문: [논문 본문](https://arxiv.org/html/2504.07981v1)
- 읽은 판본: arXiv:2504.07981v1
- 분류: 정적 전문 desktop grounding · visual search
- 정리일: 2026-12-06

## Summary

전문 소프트웨어의 고해상도 전체 화면에서 지시한 작은 UI 요소를 찾는 benchmark다. 1,581개 지시·화면, 23개 앱과 3개 OS를 포함하며 ScreenSeekeR 검색 baseline을 제안한다.

## Motivation

일반적인 모바일·웹 화면과 잘린 영역의 grounding 성능은 복잡한 CAD·개발·영상·분석 도구의 작은 표적을 다루는 능력을 충분히 보여주지 못한다.

## Problem

자연어 지시와 고해상도 screenshot에서 목표 위치를 예측한다. 화면 해상도와 상대적으로 작은 target이 기존 grounder 성능을 얼마나 제한하는지 분석한다.

## Challenges

표적 면적은 평균 화면의 0.07%로 작고, 여러 창·패널·외부 도구가 섞인다. 단순 확대는 잘못된 첫 예측을 확대할 수 있고, 무작정 crop하면 목표의 문맥을 잃는다.

## Solutions

5년 이상 사용 경험이 있는 전문가가 실제 작업 화면과 정답 영역을 기록하고 여러 annotator가 지시·box를 검수한다. 무학습 baseline으로 반복 zoom/narrowing/ReGround를 비교한다. ScreenSeekeR는 GPT-4o planner가 유망 영역·주변 요소를 제안하고 grounder의 후보를 scoring·NMS한 뒤 재귀적으로 좁혀 최종 좌표를 찾는다.

## Evaluation

§3–5의 정답 box 안에 예측 지점이 드는 정확도를 사용한다. OS-Atlas-7B의 직접 grounding **18.9%**를 ScreenSeekeR가 **48.1%**로 높였다고 보고한다. 학습 없는 개선이지만 planner의 추가 호출·지식·검색 비용을 사용하므로 동일 단일 추론 비용 비교는 아니다. 논문의 '254% relative improvement' 표현은 48.1/18.9의 비율과 상대 증가량을 혼동할 수 있어 여기서는 원 정확도를 기록한다. Android 실행 benchmark가 아니다.

프로젝트 연결: 정보 추가 효과를 crop·추가 추론 예산 효과와 분리하는 설계 참고다.

