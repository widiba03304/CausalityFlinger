# MobileAgentBench — An Efficient and User-Friendly Benchmark for Mobile LLM Agents

- 원문: [논문 본문](https://arxiv.org/html/2406.08184v1)
- 읽은 판본: arXiv:2406.08184v1
- 분류: live Android · VH와 accessibility event 기반 판정
- 정리일: 2026-12-06

## Summary

10개 SimpleMobileTools 앱의 100개 task로 모바일 agent를 자동 평가한다. 최종 VH 상태와 접근성 event를 결합하고 작은 코드 변경으로 기존 agent를 연결하도록 설계한다.

## Motivation

동일 task의 여러 해결 경로와 일시적 저장 알림 등 때문에 행동 순서 또는 마지막 UI만으로는 완료를 정확하게 판단하기 어렵다.

## Problem

에이전트의 실행을 방해하지 않고 목표를 실시간 판정하며 성공·불필요한 단계·종료 오류·시간·token 비용을 수집한다.

## Challenges

저장 버튼을 눌러도 같은 페이지에 남을 수 있다. 다른 페이지로 이동해 확인하면 agent 상태를 바꾸고, UIAutomator는 지속 animation에서 VH를 얻지 못한다. agent가 작업 완료와 종료를 일치시키지 못하는 문제도 있다.

## Solutions

task별 Python 판정 함수가 VH 조건을 검사하고, Android AccessibilityService listener가 button click·window change 등 event를 socket으로 전달한다. 상태와 event 순서를 함께 검사해 다른 경로를 허용한다. 실제 기기와 emulator를 지원하고 task 난도를 최소 행동 수로 나눈다.

## Evaluation

§3–5 기준 AppAgent·MobileAgent·AutoDroid·AndroidArena·CogAgent를 비교한다. 주 환경은 Pixel 3a/Android 14지만 AutoDroid는 의존성 때문에 Android 9를 사용한다. AppAgent 사전 탐색은 켜고 CogAgent는 4-bit·이력 없는 설정이므로 framework 비교에서 이를 명시해야 한다. 성공 task에서만 step efficiency를 구하고 최대 단계는 최소 단계의 두 배다. 논문의 FN/FP는 각각 조기/늦은 종료를 뜻하므로 일반 classifier 명칭과 혼동하지 않는다.

프로젝트 연결: 접근성 event를 실행 판정에 사용하는 직접 선행연구다. event 기반 검증 자체를 신규 기여로 주장할 수 없다.

