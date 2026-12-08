# Mobile-Agent-v2: Mobile Device Operation Assistant with Effective Navigation via Multi-Agent Collaboration

- 원문: [논문 본문](https://arxiv.org/html/2406.01014v1)
- 읽은 판본: arXiv:2406.01014v1
- 분류: 계획·결정·반성 분리·단기 메모리
- 정리일: 2026-12-06

## Summary

계획, 행동 결정, 행동 후 반성을 분리하고 과거 화면의 중요한 내용을 보관하는 메모리를 추가한다. 긴 이력의 정보 누락과 잘못된 실행을 줄이려는 프레임워크다.

## Motivation

단일 모델이 화면 해석·업무 진행 추적·오류 복구를 모두 수행하면 복잡한 업무에서 요구 사항을 잊거나 실수를 반복한다.

## Problem

현재 화면뿐 아니라 완료한 하위 목표와 다른 앱에서 읽은 정보를 결정에 연결하고 행동의 실제 효과를 확인해야 한다.

## Challenges

긴 원본 이력을 넣으면 비용과 주의 분산이 커진다. 화면 전후 차이를 정확히 판단하기 어렵고 모델이 모르는 앱 사용법도 남는다.

## Solutions

OCR/아이콘 검출/아이콘 설명 모듈이 요소와 좌표를 제공한다. planning agent가 진행 상태를 요약하고 decision agent가 메모리와 반성을 참고해 실행한다. reflection agent는 행동 전후 screenshot을 비교한다. 별도 knowledge injection 조건에서는 운영 힌트를 사람이 추가한다. 이는 시스템 내부 상태의 관측과는 다른 종류의 정보다.

## Evaluation

§3–4를 검토했다. Android 영어와 HarmonyOS 비영어를 합해 88개 지시를 실제 실행한다. 표4 ablation에서 전체 구성의 basic SR 88.6%, advanced SR 61.4%를 보고하며 역할과 메모리를 제거해 비교한다. knowledge injection은 원래 실패한 지시에만 힌트를 주므로 독립적으로 고정된 일반 지식 조건과 다르다. 단일 단계 변환 평가의 SR=decision accuracy는 원래 다단계 task SR과 구분해야 한다. 역할 분리의 이득에는 호출량 증가가 함께 포함된다.

