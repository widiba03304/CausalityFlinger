# Mobile-Agent: Autonomous Multi-Modal Mobile Device Agent with Visual Perception

- 원문: [논문 본문](https://arxiv.org/html/2401.16158v2)
- 읽은 판본: arXiv:2401.16158v2
- 분류: 시각 도구·단일 VLM 계획·자기 수정
- 정리일: 2026-12-06

## Summary

GPT-4V의 화면 이해와 OCR·아이콘 검출을 결합해 모바일 앱을 조작한다. 과거 행동과 현재 screenshot으로 다음 행동을 계획하고 잘못된 행동을 자기 수정한다.

## Motivation

VLM은 화면의 의미를 설명할 수 있어도 정확한 좌표를 출력하는 데 약하다. UI 트리에 의존하지 않는 시각적 실행 경로를 만들려 한다.

## Problem

자연어로 표현한 클릭 대상을 실제 좌표로 연결하고 복잡한 지시의 요구 사항을 실행 끝까지 유지해야 한다.

## Challenges

중복 텍스트, 비슷한 아이콘, 없는 요소에 대한 환각, 무효 클릭과 목표 누락이 발생한다.

## Solutions

OCR이 텍스트 좌표를 제공하고 Grounding DINO+CLIP이 아이콘 설명을 위치로 변환한다. 중복 텍스트는 crop을 보여 재선택한다. Observation–Thought–Action 형식과 행동 이력으로 계획하며 화면 변화가 없거나 잘못된 페이지가 나오면 재시도한다. 종료 전 전체 요구 충족 여부를 다시 점검한다. 추가 정보는 Android 내부 상태가 아니라 시각 인식 도구의 출력이다.

## Evaluation

§2–3을 검토했다. Mobile-Eval은 10개 일반 앱과 앱 간 업무에 명확/복합/추상 지시를 구성한다. task 성공 외 process score, 사람 대비 단계 효율, 참조 단계 중 완료 비율을 따로 보고한다. 본문은 일부 completion 관련 수치를 서로 다르게 표현하므로 약 90%라는 홍보 수치를 단일 SR로 사용하지 않는다. 소규모 자체 과제와 수동 단계 평가이며, 후속 Mobile-Agent-v2가 새로 만든 더 어려운 88개 지시와 동일한 평가가 아니다.

