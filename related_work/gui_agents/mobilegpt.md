# MobileGPT: Augmenting LLM with Human-like App Memory for Mobile Task Automation

- 원문: [논문 본문](https://arxiv.org/html/2312.03003v3)
- 읽은 판본: arXiv:2312.03003v3
- 분류: VH 계층·하위 업무 메모리·재실행
- 정리일: 2026-12-06

## Summary

Explore–Select–Derive로 앱 업무를 수행하고 화면·하위 업무·행동을 계층적으로 기억한다. 새 지시를 추론하는 cold-start와 이전 업무를 변형해 재생하는 warm-start를 구분한다.

## Motivation

모바일 업무는 반복되지만 매번 LLM이 모든 단계를 다시 계획하면 느리고 불안정하다. 사람이 앱 사용법과 하위 업무를 기억하듯 실행 경험을 재사용하려 한다.

## Problem

한 번 배운 업무를 인자와 화면 콘텐츠가 달라져도 재사용하고 여러 업무가 공통 하위 절차를 공유하게 해야 한다.

## Challenges

겉모습이 다른 같은 기능 화면과 비슷하게 생긴 다른 기능 화면을 구별해야 한다. 저장된 노드 index는 콘텐츠 변화에 취약하고, 잘못된 경험을 저장하면 오류가 반복된다.

## Solutions

계층 정보를 유지한 Android layout 텍스트를 입력한다. 기능별 화면 노드와 parameterized subtask edge로 앱 메모리를 구성한다. key UI 속성으로 페이지를 판별하고 attribute matching이 실패하면 LLM의 in-context adaptation을 사용한다. 필요한 인자는 slot-filling하고 사용자가 실행을 수리할 수 있다. 본 프로젝트에는 현재 VH 외 기능별 메모리와 과거 성공·실패 정보의 실험 축을 제안한다.

## Evaluation

§4–7을 검토했다. 자체 데이터는 8개 앱/80개 task에 인자를 바꾼 지시 2개씩 총 160개다. 세 데이터셋의 중복·폐기 항목을 제외한 비교는 18개 앱/185개 task이며 그 비교에는 HITL 수리를 쓰지 않는다. 별도 ablation의 warm-start 98.75%는 cold-start 실패를 사람이 수리한 경로가 저장된 조건이다. 이 값을 완전 자율 첫 실행 SR로 읽으면 안 된다. 23명 사용성 연구도 포함한다. 비용·지연 비교는 모든 방법이 성공한 77개 task 조건이며 사전 탐색도 필요하다.

