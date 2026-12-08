# Mobile-Agent-E: Self-Evolving Mobile Assistant for Complex Tasks

- 원문: [논문 본문](https://arxiv.org/html/2501.11733v2)
- 읽은 판본: arXiv:2501.11733v2
- 분류: 계층형 역할·경험 메모리·실행 shortcut
- 정리일: 2026-12-06

## Summary

Manager, Perceptor, Operator, Action Reflector, Notetaker를 분리하고, 업무가 끝날 때 경험에서 Tips와 실행 가능한 Shortcuts를 추출해 다음 업무에 재사용한다.

## Motivation

초기 모바일 평가가 짧은 지시 위주여서 실제 정보 수집·추천·여행 계획의 장기 실행과 경험 학습 능력을 충분히 측정하지 못한다고 본다.

## Problem

긴 업무의 목표·관측 사실·실패를 유지하고, 반복되는 하위 절차를 재사용하면서 변화한 화면에도 안전하게 적용해야 한다.

## Challenges

높은 수준의 계획과 좌표 선택에 필요한 정보가 다르다. 반복 실패는 계획 수정이 필요하지만 단일 실패마다 전체 재계획을 하면 비용이 커진다. 기억할 경험도 선별해야 한다.

## Solutions

시각 Perceptor는 OCR/아이콘 검출/설명을 제공하고 XML은 쓰지 않는다. Manager는 screenshot·진행·노트를 보고 계획하며 Operator는 세부 인식·최근 행동·오류를 받는다. 반복 오류를 상위 역할로 escalate한다. Shortcuts는 전제 조건과 인자를 가진 원자 행동 묶음이고 Tips는 자연어 교훈이다. 가중치 업데이트 없이 frozen 모델의 외부 메모리를 갱신한다.

## Evaluation

§2–4를 검토했다. Mobile-Eval-E는 25개 수작업 지시/5개 시나리오이며 76%가 multi-app이다. 인간 rubric의 Satisfaction Score가 주 지표로, 완전 성공 SR과 다르다. GPT-4o 조건의 기존 방법 대비 22.1% 및 evolution 포함 33.9% 개선은 해당 지표의 상대 비교다. 각 시나리오의 5개 지시는 메모리를 공유하고 경험 추출 시 아직 실행하지 않은 미래 지시도 제공한다. 미래 task를 모르는 lifelong setting과 구분해야 한다. 반복·에러 종료와 40회 iteration cap도 성능을 좌우한다.

