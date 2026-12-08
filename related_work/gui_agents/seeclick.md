# SeeClick — Harnessing GUI Grounding for Advanced Visual GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2401.10935v2)
- 읽은 판본: arXiv:2401.10935v2 (2024-02-23)
- 분류: screenshot 기반 · grounding pre-training · task-specific fine-tuning
- 정리일: 2026-12-06

## Summary

Qwen-VL을 GUI grounding 데이터로 추가 학습해 screenshot과 자연어에서 클릭·타이핑 행동을 생성하는 visual GUI agent다. ScreenSpot을 함께 제안하고, grounding 개선이 모바일·웹 navigation 성능과 연결되는지 실험한다.

## Motivation

HTML·DOM·Android view hierarchy는 항상 얻을 수 없고 길며, 아이콘과 시각 배치를 충분히 전달하지 못한다. 화면을 공통 관찰 형식으로 사용하면 플랫폼별 관찰·행동 인터페이스 의존을 줄일 수 있다.

## Problem

일반 VLM이 화면을 설명하는 능력과 실제로 정확한 좌표를 지정하는 능력 사이의 격차를 줄인다. 고수준 task와 이전 행동 이력에서 다음 행동을 고르고, 목표 위치를 screenshot 안에 ground해야 한다.

## Challenges

작은 widget, 텍스트 없는 아이콘, 동적 배치와 복잡한 웹 화면이 어렵다. 데이터 split이 지시를 공유하면 반복 시연을 암기한 성능으로 보일 수 있다. grounding 능력만으로 여러 단계 정책이 완성되지도 않는다.

## Solutions

웹 element의 text·attribute와 위치를 자동 수집하고 OCR 역방향 task를 추가한다. 모바일 widget captioning을 지시→좌표로 뒤집고 RICO·화면 요약과 일반 시각 지시 데이터를 섞어 약 1M 학습 자료를 구성한다. Qwen-VL visual encoder와 LLM에 LoRA를 적용하며, 이후 MiniWob·AITW·Mind2Web의 해당 train split으로 fine-tuning한다.

## Evaluation

§3–5, Tables 1–5 기준이다. ScreenSpot 53.4%; AITW의 지시 기준 분할에서 화면별 action matching **59.3%**, click accuracy 66.4%다. AITW는 한 지시의 반복 trajectory가 train/test에 섞이지 않도록 instruction-wise split을 사용한다. MiniWob은 겹치는 35개/45개 task 집합을 나누고 task당 50 seed의 실행 성공률을 집계한다. Mind2Web의 step score와 AITW action match는 live mobile task 성공률이 아니다. 복잡한 drag·double-click 등은 범위에서 제한된다.

프로젝트 연결: XML 없이 시각으로 동작하는 기준이다. 추가 접근성·runtime 정보를 줄 때 모델 학습 변경과 관찰 정보 변경의 효과를 분리해야 한다.

