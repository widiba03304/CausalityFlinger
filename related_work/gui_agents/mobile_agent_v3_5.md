# Mobile-Agent-v3.5: Multi-platform Fundamental GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2602.16855v1)
- 읽은 판본: arXiv:2602.16855v1
- 분류: GUI-Owl-1.5·tool/memory·다중 플랫폼 RL
- 정리일: 2026-12-06

## Summary

Qwen3-VL 기반 GUI-Owl-1.5를 제안하며 여러 모델 크기와 instruct/thinking 형태로 GUI 및 tool을 다룬다. 웹 렌더링 가상 환경, 통일 CoT, 다중 플랫폼 RL을 결합한다.

## Motivation

실제 앱에서 CAPTCHA·불안정한 피드백 때문에 얻기 어려운 상호작용 데이터를 보완하고, 장기 업무에 필요한 기억·도구 사용 능력을 확대하려 한다.

## Problem

실제 환경과 가상 환경에서 나온 데이터를 하나의 정책으로 학습하고, 여러 플랫폼의 최적화가 서로 방해하지 않도록 해야 한다.

## Challenges

GUI 지식, action의 예상 효과, 반성, 진행 상태가 분리되어 있다. grouped rollout이 모두 성공/실패하면 학습 신호가 없어지고 데이터 수집 중 오류 prefix도 처리해야 한다.

## Solutions

DAG 기반 지시와 checkpoint로 성공 prefix를 보존하고 가상 환경에서 원자 행동·문서 편집 등을 대규모 생성한다. 문서/포럼의 지식을 QA로 변환하고 action-conditioned 다음 화면 설명을 world-model supervision으로 쓴다. observation/memory/reflection/progress를 통일한 CoT와 recent-window+과거 conclusion 문맥을 사용한다. MRPO는 on-policy rollout buffer와 플랫폼별 학습 전략을 포함한다.

## Evaluation

§2–3을 검토했다. 8B-Thinking AndroidWorld 71.6%; 32B-Instruct MobileWorld 46.8%를 보고한다. ScreenSpot-Pro 72.9%와 crop refinement 사용 80.3%는 조건이 다르다. CoT 제거 시 AndroidWorld 71.6→65.0%다. 가상 환경 제거의 86.7→50.0% Mobile-Eval은 자체 중국 앱 평가이며 초기 Mobile-Agent의 동명 benchmark와 구분해야 한다. 초록은 235B까지 언급하지만 상세 평가는 주로 2/4/8/32B의 6개 variant다. 모든 최대 점수를 한 모델의 성능으로 묶어서는 안 된다.

