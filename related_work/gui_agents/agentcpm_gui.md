# AgentCPM-GUI: Building Mobile-Use Agents with Reinforcement Fine-Tuning

- 원문: [논문 본문](https://arxiv.org/html/2506.01391v2)
- 읽은 판본: arXiv:2506.01391v2
- 분류: 8B 모바일 모델·압축 행동·GRPO
- 정리일: 2026-12-06

## Summary

MiniCPM-V 기반 8B에 인식 학습, 행동 SFT, reinforcement fine-tuning을 순차 적용한 모바일 GUI 모델이다. 짧고 조합 가능한 action 표현을 제안한다.

## Motivation

모바일에 적합한 작은 모델은 시각 정렬·행동 일관성·추론을 함께 강화해야 한다. 장황한 행동 출력도 지연과 형식 오류를 늘린다.

## Problem

다양한 중국어·영어 앱 데이터를 통일하고 생성 길이를 줄이면서 목표에 맞는 행동을 학습해야 한다.

## Challenges

GUI-only 학습 후 RL에서 reasoning이 반복·붕괴할 수 있다. 화면 기록의 잘못된 행동과 중복 궤적도 학습 신호를 오염시킨다.

## Solutions

POINT/TYPE/PRESS/STATUS 및 방향·duration을 압축 JSON으로 표현하고 조합 행동을 허용한다. 30개 이상 중국 앱에서 사람이 확인한 55K 궤적/470K 단계를 모으고 thought를 보강한다. 공개 영어 corpus와 일반 multimodal SFT를 섞는다. GRPO는 형식 및 참조 행동·box 정확도를 보상하며 비동기 rollout 시스템으로 학습한다.

## Evaluation

§3–4를 검토했다. CAGUI는 screenshot+XML에서 만든 중국 앱 grounding/행동 평가다. CAGUI 행동 Type Match 96.9%, Exact Match 91.3%, Bbox2Text 58.2%를 보고한다. TM/EM은 offline 단계 정확도이며 end-to-end task SR이 아니다. box 출력 baseline은 IoU, point 모델은 위치 판정을 쓰므로 metric 조건도 봐야 한다. GUI-Odyssey의 OS-Atlas 비교는 train/test split이 달라 논문도 직접 비교 불가를 표시한다.

