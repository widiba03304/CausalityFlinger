# AMEX — Android Multi-annotation Expo Dataset for Mobile GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2407.17490v2)
- 읽은 판본: arXiv:2407.17490v2 (2025-05-29)
- 분류: 다층 Android annotation · grounding/기능 설명/trajectory
- 정리일: 2026-12-06

## Summary

UI 요소의 위치만이 아니라 문맥 속 기능 설명과 긴 행동 궤적을 함께 제공하는 Android 데이터셋이다. 110개 앱의 104K 이상 screenshot을 수집하고, 이 데이터로 SPHINX 기반 SphAgent를 학습한다.

## Motivation

아이콘 종류나 좌표만 학습하면 그 요소가 현재 화면에서 무슨 일을 하는지 충분히 알기 어렵다. 기존 시연은 짧거나 XML에서 뽑은 위치가 부정확할 수 있어, 기능 이해와 실행을 연결하는 감독 정보가 필요하다.

## Problem

화면을 이해하고 상호작용 가능한 요소를 찾은 뒤 자연어 task를 여러 행동으로 분해하는 데 필요한 annotation을 구축한다. 원래 아이콘의 외형 분류보다 실제 affordance와 기능을 표현하는 문제다.

## Challenges

이미지·텍스트가 합쳐진 compound element를 단일 외형 분류로 정의하기 어렵다. XML과 screenshot이 어긋나며, 가로/세로 scrollable 영역이 중요하다. 앱 버전과 사람의 조작 전략 차이 때문에 데이터셋 사이 domain shift가 생긴다.

## Solutions

Level I는 clickable·scrollable 요소 영역, Level II는 화면 상태와 요소 기능 설명, Level III는 복잡한 지시와 GUI-action chain이다. 사람 조작과 자동 탐색에서 screenshot/XML을 모으고 위치를 사람이 정제한다. GPT·Gemini가 만든 기능 설명도 사람이 확인한다. SphAgent는 실행 시 screenshot을 사용하는 모델이다.

## Evaluation

§4, Tables 3–6 기준이다. ScreenSpot 모바일 icon/widget에서 SphAgent **72.6%**를 보고한다. AndroidControl에서 같은 178K 학습량을 유지한 교체 실험은 high-level overall 49.8→52.8, low-level 75.8→77.7이고, 전체 AMEX를 더한 712K 조건은 각각 61.7·84.2다. AITW overall은 76.28→78.72다. 학습량 고정과 확대 조건을 구별해야 한다. 논문은 AndroidWorld online 평가를 완료하지 못했다고 명시하므로 이를 live 성공률로 해석하지 않는다.

프로젝트 연결: 기능 설명이라는 추가 정보가 유용한지 검증한 직접 관련 사례다. 시스템 실행 근거는 이런 의미 annotation과 별도 축으로 비교할 수 있다.

