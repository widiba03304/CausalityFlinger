# MobileUse: A GUI Agent with Hierarchical Reflection for Autonomous Mobile Operation

- 원문: [논문 본문](https://arxiv.org/html/2507.16853v1)
- 읽은 판본: arXiv:2507.16853v1
- 분류: 시각 에이전트·다중 시간 범위 반성·사전 탐색
- 정리일: 2026-12-06

## Summary

사전 앱 탐색 후 Operator와 Progressor, 행동·궤적·전체 목표 수준 Reflector를 협력시켜 모바일 업무를 실행한다. MobileUse는 Minitap의 mobile-use 소프트웨어와 별개의 논문이다.

## Motivation

단계별 행동만 예측하면 잘못된 클릭, 반복 루프, 장기 목표 누락이 누적된다. 서로 다른 시간 범위에서 오류를 확인하고 필요한 경우에만 반성을 호출하려 한다.

## Problem

즉시 행동 효과와 최근 궤적의 진전, 최종 요구 사항 충족을 나누어 검증하고 이를 다음 결정에 연결해야 한다.

## Challenges

VLM 반성도 오류를 만들 수 있고 매번 여러 모델을 호출하면 지연이 증가한다. 사전 탐색 지식의 효과도 반성 프레임워크 자체와 분리해야 한다.

## Solutions

Action Reflector는 전후 화면과 차이 영역을 보고, Trajectory Reflector는 반복 행동·반복 화면·누적 오류에 따라 실행된다. 종료 요청 때 Global Reflector가 이력과 최근 4개 screenshot을 검토한다. reflection-on-demand와 진행 요약을 사용하고 지시 없이 탐색한 앱 지식을 검색해 전달한다. 본 프로젝트의 전후 변화·정체 감지 정보를 실험할 근거가 된다.

## Evaluation

§3–4를 검토했다. Qwen2.5-VL-72B 기반 AndroidWorld 62.9%, AndroidLab 44.2% SR을 보고한다. 동일 기본 모델 대비 +27.9pp다. ablation에서 계층 반성은 +12.1pp, 추가 사전 탐색은 +1.3pp를 보고해 구성 요소 효과를 구분한다. 반성이 18개 실패를 수정하지만 오판도 존재한다. 추가 실행 단계와 모델 호출을 허용한 이득이므로 지연·호출 예산도 맞춰야 한다. 실험은 주로 emulator의 두 benchmark다.

