# B-MoCA — Benchmarking Mobile Device Control Agents across Diverse Configurations

- 원문: [논문 본문](https://arxiv.org/html/2404.16660v3)
- 읽은 판본: arXiv:2404.16660v3
- 분류: live Android · device/UI/language randomization
- 정리일: 2026-12-06

## Summary

131개 일상 task와 다양한 기기 구성을 제공해 모바일 제어 agent의 일반화를 평가한다. 초기판의 60개 task와 다른 2025 v3 판본이다.

## Motivation

하나의 기기·언어·아이콘 배치에서 잘 수행하는 정책은 실제 사용자의 다른 구성에서 실패할 수 있다. 환경 변화에도 유효한 agent와 학습 자료가 필요하다.

## Problem

task 목표를 유지하면서 UI 배치·크기·배경·언어·기기를 바꿀 때 성능이 유지되는지 측정한다.

## Challenges

큰 글자/DPI가 스크롤과 화면 구조를 바꾸고, 목표 앱이 홈에 없으면 탐색이 필요하다. 시연을 그대로 모방하면 새로운 기기의 다른 요소를 누를 수 있다. 이미지 추가도 문맥 길이·노이즈를 늘린다.

## Solutions

시스템 정보·앱 데이터·VH 속성을 검사하는 rule-based success detector를 제공한다. 45개 구성을 train 35/test 10으로 나누고 text·multimodal foundation agent, LoRA Llama-3, VLM encoder 기반 BC를 비교한다. BC의 385개 discrete action은 격자 tap 378개·scroll 4개·navigation 3개다.

## Evaluation

§4 기준 전체 131개 task의 zero-shot 비교와 6개 어려운 대표 task의 상세 비교를 분리한다. 여러 시연·시각 입력을 더한다고 항상 개선되지 않는다. BC를 7개→35개 환경에서 학습하면 대표 Language task 성공률이 **23→53%**로 증가한다. 이는 전체 task 평균이 아니다. 언어·DPI·아이콘 배치 각각을 따로 바꾸는 분석이 있다.

프로젝트 연결: trace 메모리가 특정 UI 구성만 암기하는지 검증하기 좋다. 추가 시스템 신호가 배치·언어 변화에도 이득을 유지하는지 확인할 수 있다.

