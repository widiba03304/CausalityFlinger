# Qwen-UI-Agent Technical Report: Toward Next-Generation Real-World Centric Foundation GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2607.28227v1)
- 읽은 판본: arXiv:2607.28227v1
- 분류: 실기기 학습·GUI/CLI/API·배치 행동·외부 이벤트
- 정리일: 2026-12-06

## Summary

MAI-UI의 후속으로 실기기, desktop, web, DeepSearch를 통합한다. screenshot·CLI 결과·API 응답을 관측하고 여러 행동을 한 번에 내보내며 알림 기반 proactive harness를 추가한다.

## Motivation

벤치마크용 단일 GUI 루프만으로는 실제 장치의 변동성과 여러 도구·기기를 오가는 업무를 처리하기 어렵다. 환경·데이터·학습·harness를 함께 확대하려 한다.

## Problem

실제 장치의 동시 실행, 자동 task/verifier 생성, 장기 정책 학습과 GUI/프로그램 조작의 적절한 선택을 지원해야 한다.

## Challenges

실제 네트워크·계정·앱 장애와 모델 실패를 구분하기 어렵다. 긴 궤적의 학습 비용, 영역별 간섭, 과도한 반복 및 민감 행동, 배치 행동 도중 상태 변화가 문제다.

## Solutions

redroid sandbox와 physical-device virtual display를 함께 운영한다. agent-driven data flywheel이 task·환경·verifier·실패 분석을 반복한다. domain expert SFT와 model merging, action RL, online RL을 결합한다. gui/cli_command/api_call/ask_user를 통일하고 알림에서 업무를 시작하는 harness가 장기 문맥을 유지한다. GUI-only mobile 조건과 CLI가 허용된 desktop 조건의 권한 차이를 명시해야 한다.

## Evaluation

§2–4 및 limitations를 검토했다. 27B MobileWorld **GUI-only subset**은 50-step 82.1%, 100-step 85.5%다. 201개 전체 MobileWorld SR로 읽으면 안 된다. 자체 MobileWorld-Real은 409개 task/104개 앱, SR 92.2%; AndroidDaily 97.5%를 보고한다. 실기기는 5개 VLM judge의 AutoJudge를 쓰고 env_error를 분모에서 제외한다. 666개 인간 검토 궤적과 일치 92.8%여서 잔여 판정 오차가 있다. desktop GUI+CLI 성능과 모바일 시각 성능도 분리해야 한다. 이 수치는 논문 저자의 보고이며 동일 harness로 독립 재실행한 결과가 아니다.

