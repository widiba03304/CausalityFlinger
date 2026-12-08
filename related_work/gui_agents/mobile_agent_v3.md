# Mobile-Agent-v3: Fundamental Agents for GUI Automation

- 원문: [논문 본문](https://arxiv.org/html/2508.15144v2)
- 읽은 판본: arXiv:2508.15144v2
- 분류: GUI-Owl 기반 모델·경험 생성·협력 프레임워크
- 정리일: 2026-12-06

## Summary

GUI-Owl이라는 native GUI 모델과 이를 여러 역할로 사용하는 Mobile-Agent-v3 프레임워크를 함께 제안한다. 모델 자체의 성능과 역할 기반 시스템의 성능을 분리해서 읽어야 한다.

## Motivation

기존 모델은 플랫폼별 시각 행동에 특화되거나 범용 API의 prompt에 의존한다. grounding·계획·전이 이해와 협업 지시 이행을 함께 학습하는 기반 모델을 만들려 한다.

## Problem

시각적 실행 데이터를 확장하고 reasoning의 품질을 검증하며, 긴 궤적의 희소 보상으로 정책을 개선해야 한다.

## Challenges

LLM이 만든 생각이 실제 행동으로 이어지는지 확인하기 어렵다. 온라인 rollout이 비싸고 실패가 많으며, 긴 문맥은 추론 비용과 정보 누락을 키운다.

## Solutions

Qwen2.5-VL 기반 7B/32B에 self-evolving trajectory 생성·정확성 filtering·task별 guidance를 적용한다. 전후 화면으로 행동 효과를 설명하는 자료와 계획 지식을 학습하고 reasoning 후 실제 행동을 다시 예측해 선별한다. 정적 GRPO와 trajectory-aware relative policy optimization을 사용한다. framework는 RAG, Manager, Worker, Reflector, Notetaker를 연결하며 최근 1–3개 화면과 요약을 유지한다.

## Evaluation

§2–5 및 §7을 검토했다. GUI-Owl-7B는 AndroidWorld 66.4%, OSWorld-Verified 29.4%를 보고한다. framework 평가 표8은 AndroidWorld에서 Mobile-Agent-E에 모델을 넣는 조건으로 GUI-Owl-32B 62.1%를 보고하므로 native 점수와 직접 합치면 안 된다. OSWorld framework 평가는 일부 subset이다. trajectory RL ablation도 OSWorld에서 수행되어 모바일에 대한 동일 효과의 직접 증거는 아니다. 프로젝트에서는 이미지 이력, 전이 설명, RAG와 메모리를 별도 정보 축으로 볼 수 있다.

