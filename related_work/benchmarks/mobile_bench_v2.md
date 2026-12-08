# Mobile-Bench-v2 — A More Realistic and Comprehensive Benchmark for VLM-based Mobile Agents

- 원문: [논문 본문](https://arxiv.org/html/2505.11891v3)
- 읽은 판본: arXiv:2505.11891v3
- 분류: offline graph 다중 경로 · noise · clarification
- 정리일: 2026-12-06

## Summary

graph 형태의 모바일 UI corpus에서 여러 경로를 허용하고, 광고·팝업과 모호한 지시를 별도 split으로 평가한다. 단순 행동 정답 맞히기와 현실의 분기·복구 차이를 줄이려는 benchmark다.

## Motivation

live 환경은 보상과 상태가 흔들리고, static 단일 경로는 올바른 대안을 벌점 처리한다. 너무 깨끗한 화면과 완전한 지시는 실제 사용자 상황을 반영하지 못한다.

## Problem

기록된 graph 안에서 목표·핵심 slot을 달성하는 경로를 찾고, noise 처리·잘못된 분기 복구·필요한 사용자 질문을 수행하는지 평가한다.

## Challenges

비슷한 버튼의 문맥별 기능, 잘못 생성된 지시, 광고 종료 시점과 관찰 지연, 질문을 통해 얻을 수 있는 정보의 범위를 관리해야 한다.

## Solutions

GIAS가 GUI 설명→행동 의도→화면 사이 slot→template 채우기 순서로 지시를 생성한다. Common은 49개 앱의 12,854개 지시·800 template이며, noisy/ambiguous는 각각 100개 지시다. 실제 noisy 앱과 AITZ에 광고를 삽입한 split을 구분한다. 빠진 slot에 대응하는 Q&A를 제공하되 행동 정답이나 요소 기능을 직접 묻는 질문은 제한한다.

## Evaluation

§3–4, Tables 3–7 기준 비용 때문에 Common의 zero-shot은 **Random-800**을 사용한다. single-path의 전체 행동 일치와 multi-path의 최종 페이지 도달 SR을 구별한다. TYPE 정확도가 높아도 grounding 오류가 남고, multi-path에서는 model의 오판이 이후 상태를 바꾼다. noisy 데이터 학습과 clarification의 이득은 모델·split별로 다르다. 이 판본의 12,854를 다른 표기의 12,856과 섞지 않는다. offline graph는 실제 Android runtime의 모든 분기를 포함하지 않는다.

프로젝트 연결: 관찰 지연으로 팝업이 사라진 뒤 다른 요소를 누르는 사례는 입력·관측 시점 연구와 직접 연결된다.

