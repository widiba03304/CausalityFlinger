# InfiGUI-R1: Advancing Multimodal GUI Agents from Reactive Actors to Deliberative Reasoners

- 원문: [논문 본문](https://arxiv.org/html/2504.14239v1)
- 읽은 판본: arXiv:2504.14239v1
- 분류: 추론 증류·subgoal 보상·오류 복구 RL
- 정리일: 2026-12-06

## Summary

Actor2Reasoner라는 두 단계 학습으로 Qwen2.5-VL-3B에 공간 추론을 주입하고 계획·오류 복구를 강화한다.

## Motivation

화면에서 행동으로 직접 매핑하는 작은 모델은 즉시 하위 목표를 추론하지 못하거나 실패 이후 복귀하지 못한다. 추론이 필요한 샘플에 학습을 집중하려 한다.

## Problem

인식 실패와 목표 분해 실패를 구분하고, 학습 시 subgoal 정보를 활용해 실행 시 높은 수준 지시만으로도 행동하게 해야 한다.

## Challenges

모든 실패에 긴 reasoning을 붙이면 학습 자원이 낭비된다. 잘못된 행동을 보상하면 안 되지만 계획 일부가 맞은 경우에는 유용한 피드백도 필요하다.

## Solutions

전체 목표만 주면 틀리지만 정답 subgoal을 주면 맞는 샘플을 reasoning bottleneck으로 고른다. teacher의 공간 추론을 SFT하고 RLOO로 형식·행동·좌표·subgoal 의미 유사도를 보상한다. prone-to-error 단계에서 잘못된 상태를 탈출하고 복구하는 사례를 구성한다. AndroidControl의 정답 하위 지시는 학습 감독 정보다.

## Evaluation

§3–4를 검토했다. AndroidControl 10K 궤적과 reflection 2K 및 grounding/일반 추론 자료를 사용한다. ScreenSpot 87.5%, ScreenSpot-Pro 35.7%를 보고한다. AndroidControl High/Low의 SR은 주어진 화면에서 행동을 맞히는 offline 지표이며 실제 기기 장기 업무 성공률이 아니다. RL도 참조 행동/box와 비교하는 reward를 많이 사용하므로 전체 업무를 Android에서 직접 trial-and-error 학습한 것으로 설명하면 부정확하다.

