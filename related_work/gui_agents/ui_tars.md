# UI-TARS: Pioneering Automated GUI Interaction with Native Agents

- 원문: [논문 본문](https://arxiv.org/html/2501.12326v1)
- 읽은 판본: arXiv:2501.12326v1
- 분류: native screenshot 모델·사고/행동·반성 학습
- 정리일: 2026-12-06

## Summary

screenshot을 보고 thought와 행동을 직접 생성하는 end-to-end GUI 모델이다. 인식·grounding·통일 행동·추론·온라인 경험 학습을 하나의 정책에 통합한다.

## Motivation

상용 API를 복잡한 prompt와 역할로 감싼 시스템은 구성과 비용이 크고 모델 자체를 개선하기 어렵다. GUI 사용 능력을 가중치에 학습하려 한다.

## Problem

정밀한 인식부터 장기 계획·오류 복구까지 연결하고, 충분하지 않은 고품질 상호작용 데이터를 지속적으로 확장해야 한다.

## Challenges

작은 UI 요소, 플랫폼별 행동, 성공 시연만으로 부족한 실패 복구, 정답 행동을 보고 그럴듯하게 사후 생성한 reasoning의 편향이 문제다.

## Solutions

Qwen2-VL 기반 2B/7B/72B에 약 50B token을 활용한다. perception/grounding/trace 데이터를 통합하고 최근 5개 화면과 과거 thought/action을 사용한다. 정답 행동을 미리 보여주지 않고 여러 thought–action을 생성해 맞는 것을 선별하는 bootstrapping, VM rollout·규칙/VLM/사람 filtering, 오류–수정 쌍의 reflection tuning과 DPO를 사용한다.

## Evaluation

§4–5를 검토했다. 원 논문의 AndroidWorld SR은 46.6%, OSWorld는 50-step 24.6%, 15-step 22.7%다. UI-TARS-1.5 등 후속 모델과 구별한다. AndroidControl/GUI-Odyssey offline step 평가와 실제 online task SR을 나눈다. OSWorld의 SFT/DPO와 다른 benchmark의 SFT checkpoint도 동일하지 않다. 사고를 길게 만드는 효과는 단일 sample·in-domain에서 항상 이득이 아니며 best-of-N 비교의 선택 비용을 고려해야 한다.

