# Mobile-Env: Building Qualified Evaluation Benchmarks for LLM-GUI Interaction

- 원문: [논문 본문](https://arxiv.org/html/2305.08144v4)
- 읽은 판본: arXiv:2305.08144v4, 2024-06-13
- 분류: Android 평가 툴킷·고정 웹 콘텐츠 재생
- 정리일: 2026-12-06

## Summary

실제 Android 앱을 호스팅하고 결과 상태, 중간 보상, 실행 중 추가 지시를 평가할 수 있는 툴킷이다. 공개 인터넷 과제 74개와 웹 리소스를 고정한 WikiHow 과제 150개를 제공한다.

## Motivation

정답 궤적과 다른 경로도 성공일 수 있고, 실시간 서버 콘텐츠가 변하면 같은 지시의 난도가 달라진다. 신뢰할 수 있는 결과 판정과 재현 가능한 실행 조건을 함께 확보하려 한다.

## Problem

공개 앱의 온라인 의존성을 통제하고 여러 종류의 시스템 신호로 목표 상태를 판정해야 한다. 사용자 의도가 실행 중 구체화되는 다중 지시 상황도 지원해야 한다.

## Challenges

앱 certificate pinning은 리소스 재생을 방해한다. 로그 하나나 최종 화면 하나로는 모든 목표를 판정하기 어렵고, 평가를 위해 앱 상태를 바꾸면 실행 자체를 오염시킨다.

## Solutions

AndroidEnv 계열 인터페이스에 screenshot/VH XML과 TOUCH/LIFT/TEXT 및 사용자 응답 행동을 제공한다. task protobuf에서 초기화·신호·보상을 선언한다. 화면 텍스트, VH, 시스템 로그, 응답 신호를 AND/OR/순서 조건으로 조합하고 listener 방식으로 중간 상태를 감시한다. WikiHow 107,448개 페이지/856,045개 리소스를 재생한다. 프로젝트의 관측 신호와 평가기 전용 신호를 나누는 데 유용하다.

## Evaluation

§3–5를 검토했다. 텍스트 에이전트는 VH를 HTML로 변환해 받고 VLM은 screenshot/SoM을 받는다. 공개 과제 SR은 GPT-4 43.24%, LLaMA-3-70B 40.54%, GPT-4V 3.04%다. 고정 WikiHow 전체에서는 LLaMA-3-70B 47.33%; VLM용 40개 부분집합에서 GPT-4V+SoM+예시 2개는 10.00%다. 동일한 평가 집합의 수치로 혼용하면 안 된다. 고정 콘텐츠의 통제성과 실제 인터넷의 변동성은 서로 다른 조건이며, 당시 VLM 결과를 현재 모델 수준으로 일반화할 수 없다.

