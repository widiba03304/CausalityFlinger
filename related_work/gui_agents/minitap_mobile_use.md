# Do Multi-Agents Dream of Electric Screens? Achieving 100% on AndroidWorld Through Task Decomposition

- 원문: [논문 본문](https://arxiv.org/html/2602.07787v2)
- 읽은 판본: arXiv:2602.07787v2
- 분류: screenshot+VH·구조적 실행·검증·복구
- 정리일: 2026-12-06

## Summary

여러 LLM 역할과 결정적 실행 노드를 결합하고 입력 read-back, 목표 검증, 루프 감지를 추가한 모바일 자동화 시스템이다. 2026년 11월 개정판은 초기 구조 분석과 최종 신뢰성 개선 평가를 구분한다.

## Motivation

모델이 올바른 행동을 의도해도 focus·키보드·입력·종료 검증이 실패하면 전체 업무가 무너진다. 최고 단일 실행 점수보다 반복 실행의 안정성을 높이려 한다.

## Problem

계획·장치 상태 해석·실행을 분리하고 실패가 뒤 행동으로 전파되는 것을 차단하며 실제 device evidence로 완료를 확인해야 한다.

## Challenges

모델의 완료 주장과 실제 상태가 다를 수 있고 같은 전략을 반복하는 루프가 생긴다. 환경별 지원 차이와 개발 과제에 맞춘 규칙도 평가 일반화를 어렵게 한다.

## Solutions

Planner/Orchestrator/Contextor/Cortex/Executor의 5개 LLM 역할과 deterministic 실행·context 절단·합류 노드를 사용한다. screenshot, UI tree, 앱·날짜 및 tool 결과를 전달한다. 입력 후 실제 문자열을 읽어 MATCH/MISMATCH 등을 비교하고 실행 묶음은 첫 실패에서 중단한다. 상태–행동 반복 detector와 evidence-based goal verifier가 재계획을 유도한다. read_full_list/inspect_rows/calculate는 screenshot 이상의 정보·연산 권한이다.

## Evaluation

§4–7을 검토했다. 최종 frozen commit의 AndroidWorld 116개 task/held-out seed 71–73에서 pass@3=100%, 평균 성공 98.0%, 모든 3회 성공인 pass^3=94.0%다. 100%를 pass@1로 읽으면 안 된다. 이 중 새 instance를 갖는 task는 92개이며 나머지까지 모두 새 과제 내용으로 바뀌는 것은 아니다. 87개 cloud/16개 phone/13개 stock emulator로 task를 나눠 실행하고 최종 내부 budget은 1,500 graph step/3,600초다. 초기 ablation은 최종판에서 재실행하지 않았다. 개발은 같은 task template의 다른 seed를 반복 사용했고 일부 goal wording별 규칙이 공개되어 있다. 정보 권한·예산·seed 일반화를 분리해 비교해야 한다.

