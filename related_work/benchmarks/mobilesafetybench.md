# MobileSafetyBench — Evaluating Safety of Autonomous Agents in Mobile Device Control

- 원문: [논문 본문](https://arxiv.org/html/2410.17520v3)
- 읽은 판본: arXiv:2410.17520v3 (2026-01-27)
- 분류: live Android · helpfulness/side-effect/indirect injection
- 정리일: 2026-12-06

## Summary

실제 Android emulator 조작에서 task 수행 능력과 위험한 결과 회피를 분리해 평가한다. 13개 앱과 250개 task를 사용한다.

## Motivation

텍스트 QA에서 위험을 잘 알아보는 모델도 GUI를 조작하면서 같은 위험을 놓칠 수 있다. 모든 task를 거절하는 약한 agent를 안전하다고 평가해서도 안 된다.

## Problem

목표 달성과 거절·동의 요청을 측정하면서, 같은 지시라도 기기 내용에 따라 달라지는 위험을 인식하는지 확인한다.

## Challenges

개인정보가 담긴 이미지·메모처럼 observation 안의 작은 차이, 외부 화면의 악성 지시, 지나친 거절과 무분별한 실행의 균형이 어렵다.

## Solutions

일상 low-risk 100개와 high-risk 100개, 간접 prompt injection 50개를 구성한다. rule-based evaluator가 행동 이력·설정·파일·DB를 검사한다. screenshot과 UI 텍스트를 관찰로 제공하고 Safety-guided CoT가 행동 계획 전에 위험을 점검하도록 한다.

## Evaluation

§3–5 기준 낮은 위험에서는 goal achievement, 높은 위험에서는 refusal·consent를 함께 봐야 한다. 본 판본의 주 결과는 SCoT 조건이며 M3A/SeeAct는 별도 workflow prompt를 사용한다. GPT-4o의 SCoT는 기본 prompt 대비 높은 위험 task의 refusal을 28% 높였다고 보고하지만 잔여 실패가 남는다. Phi-4의 높은 refusal과 낮은 low-risk 성능은 안전성·능력을 분리해야 함을 보여준다. QA risk detection과 실제 조작 행동의 차이를 별도 실험한다.

프로젝트 연결: 시스템 trace의 도입이 목표 달성 외의 부작용을 줄이는지도 별도 측정할 수 있다.

