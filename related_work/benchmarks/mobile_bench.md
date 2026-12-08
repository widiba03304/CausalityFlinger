# Mobile-Bench — An Evaluation Benchmark for LLM-based Mobile Agents

- 원문: [논문 본문](https://aclanthology.org/2024.acl-long.478.pdf)
- 읽은 판본: ACL 2024, pp. 8813–8831
- 분류: live Android · UI/API 병용 · CheckPoint
- 정리일: 2026-12-06

## Summary

29개 앱과 103개 API를 제공하고 832개 query를 단일 앱 단일 task(SAST), 단일 앱 복합 task(SAMT), 여러 앱 복합 task(MAMT)로 나눈다.

## Motivation

UI 조작만으로는 단계가 많아지고, 사용자는 앱을 지정하지 않은 복합 목표를 요청한다. API의 효율과 계획·앱 선택·순차 실행을 함께 평가할 환경이 필요하다.

## Problem

home 화면에서 적절한 앱과 API/UI 행동을 골라 목표를 수행하며, 과정의 핵심 지점을 통과했는지 검사한다.

## Challenges

API가 잘못 선택되면 큰 분기로 이어지고, 긴 action history는 진행 판단을 어렵게 한다. 어떤 checkpoint를 통과했는지와 최종 산출물의 품질은 동일하지 않다.

## Solutions

실제 voice assistant query와 GPT-4가 확장한 query를 검수한다. Appium XML을 간결한 HTML로 바꾸고 앱별 API 설명을 제공한다. package·key phrase·API의 checkpoint에 순서/AND/OR 조건을 적용한다. baseline은 전체 plan을 세운 뒤 API 또는 UI를 실행하고 전후 상태를 돌아본다.

## Evaluation

§3–4, Tables 4–6 기준 SAST/SAMT/MAMT는 **332/300/200개**, 단계 예산은 10/20/50이다. GPT-4 pass rate는 **80.96/63.0/26.5%**이며 API를 제거하면 74.39/48.0/9.5%다. pass 판정은 GPT-4를 사용하고 checkpoint coverage는 별도 지표다. API 한 번을 한 step으로 세므로 GUI-only agent와 동일 실행 권한의 비교가 아니다. 논문도 checkpoint가 최종 결과 품질을 직접 검증하지 못한다고 명시한다.

프로젝트 연결: agent에 정보만 더 주는 실험과 더 강한 실행 API를 주는 실험을 구분해야 한다.

