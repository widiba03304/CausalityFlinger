# SPA-Bench — A Comprehensive Benchmark for SmartPhone Agent Evaluation

- 원문: [논문 본문](https://arxiv.org/html/2410.15164v3)
- 읽은 판본: arXiv:2410.15164v3
- 분류: live Android · 다국어/여러 앱 · 자동 평가기
- 정리일: 2026-12-06

## Summary

영어·중국어의 단일 앱·여러 앱 작업 340개와 11개 agent의 통합 실행 환경, 성공·종료·시간·비용의 7개 지표를 제안한다.

## Motivation

기존 평가는 소수 agent와 영어·시스템 앱 중심이며, 동적 앱에서 확장 가능한 성공 판정과 실제 운영 비용 비교가 부족하다.

## Problem

서로 다른 구현의 agent를 실제 emulator에 연결하고 다양한 task의 전체 수행 성능과 종료 판단을 측정한다. 평가기 자체가 사람 판정과 얼마나 일치하는지도 확인한다.

## Challenges

외부 서버 상태는 emulator snapshot만으로 되돌릴 수 없다. 여러 앱의 긴 궤적을 한 번에 판정하기 어렵고, agent가 성공 전에 멈추거나 성공 뒤에도 계속 동작한다. 각 agent의 사전 지식·실행 권한도 다르다.

## Solutions

언어별 150개 single-app·20개 cross-app task를 만들고 사람의 golden step과 기준 상태를 기록한다. 단일 앱은 핵심 텍스트의 coarse filter와 GPT-4o fine judge를 결합하며, 여러 앱은 사람이 확인한 subtask로 trajectory를 분할해 순서대로 판정한다. worker별 emulator와 agent를 격리하고 snapshot을 복원한다.

## Evaluation

§5–6, Tables 2–3 및 Appendices D–F 기준 평가기 F1은 단일 앱 영어 **0.926**, 중국어 **0.884**, cross-app **0.845**다. M3A는 영어 단일 앱 **64.0%**, cross-app은 두 언어 합쳐 **6/40** 성공이다. AppAgent·AutoDroid의 원래 외부 지식 문서는 이 비교에서 충분히 사용되지 않았으므로 원 시스템 최적 성능과 다를 수 있다. step ratio는 성공 task에만 계산하며 batch action 정의의 영향을 받는다. 서버 데이터 정리는 일부 수동 작업을 필요로 한다.

프로젝트 연결: 잘못된 완료 선언과 불필요한 대기를 분리하고, tree/OCR 표현의 길이와 정보 품질을 함께 측정할 근거다.

