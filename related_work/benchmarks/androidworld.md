# AndroidWorld — A Dynamic Benchmarking Environment for Autonomous Agents

- 원문: [논문 본문](https://arxiv.org/html/2405.14573v5)
- 읽은 판본: arXiv:2405.14573v5
- 분류: live Android emulator · 매개변수 task · 상태 기반 평가
- 정리일: 2026-12-06

## Summary

20개 실제 앱의 116개 task를 Android 환경에서 실행하고 DB·파일·설정 등으로 결과를 판정한다. task의 매개변수를 seed로 바꿀 수 있어 고정 문장·초기 상태 이상의 평가를 지원한다.

## Motivation

기록된 행동 정답만 비교하면 다른 올바른 경로와 오류 복구를 벌점 처리한다. 실제 앱은 보상을 제공하지 않으므로, 재현 가능한 초기화와 신뢰할 수 있는 목표 검증이 필요하다.

## Problem

실제 Android에서 자연어 목표를 수행한 결과를 자동 판정하면서, task instance 변화에도 evaluator가 유효하도록 설계한다.

## Challenges

앱·시각·초기 데이터가 변하면 UI 문자열 기반 평가가 깨진다. 비동기 관찰과 행동, 정밀한 gesture, 앱 사이 메모리, seed에 따른 난도 변화를 다뤄야 한다.

## Solutions

Android 13 Pixel 6 emulator와 앱 버전을 고정하고 task마다 setup/is_successful/teardown을 구현한다. screenshot·접근성 요소와 gesture·텍스트·navigation 등의 action을 제공하며, 주로 내부 상태로 검증한다. task를 합성해 부분 보상을 지원하고 Android WebView의 MobileMiniWoB++도 통합한다. M3A와 text variant, SeeAct를 baseline으로 만든다.

## Evaluation

§4–5, Table 3 기준 best agent의 AndroidWorld 성공률 **30.6%**, 사람 80.0%를 보고한다. seed 30과 temperature 0, 통상 사람 단계 수의 두 배인 task별 예산을 사용한다. 접근성 기반 M3A의 세 seed 성공률은 27.6·26.3·33.2%다. MobileMiniWoB++ 92개 지원 task와 논문의 62개 평가 subset을 구별한다. 내부 DB 검증 권한과 agent 관찰 권한은 분리해야 한다.

프로젝트 연결: 정보 ablation의 주 실행 환경이다. 계측 AOSP로 OS를 바꾸면 공식 환경 결과와 별도 track으로 보고해야 한다.

