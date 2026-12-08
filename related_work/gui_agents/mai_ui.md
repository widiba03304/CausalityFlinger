# MAI-UI Technical Report: Real-World Centric Foundation GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2512.22047v1)
- 읽은 판본: arXiv:2512.22047v1
- 분류: native 모바일 모델·사용자 질의·MCP·기기/클라우드
- 정리일: 2026-12-06

## Summary

2B/8B/32B/235B-A22B 모델에 GUI 실행, 사용자에게 정보 요청, MCP tool 사용과 device–cloud 협력을 학습한다. MobileWorld를 함께 제시한다.

## Motivation

실제 사용자는 불완전한 요청을 하고 앱 조작만으로 비효율적인 업무가 있다. 장치의 작은 모델과 클라우드의 큰 모델 사이에도 성능·비용·개인정보 절충이 존재한다.

## Problem

시각 실행과 외부 도구·사용자 대화를 하나의 정책으로 연결하고, 실행이 벗어나면 원인을 가진 피드백으로 더 강한 모델에 넘겨야 한다.

## Challenges

성공 궤적 확보, 실제 앱의 상태 변화, 긴 horizon의 희소 보상, 모델 간 문맥 공유와 전달 시점을 해결해야 한다.

## Solutions

Qwen3-VL에서 perception/grounding SFT, navigation SFT, grounding RL, online navigation RL을 순차 적용한다. 앱 매뉴얼·사람·agent rollout과 rejection sampling으로 데이터를 확장한다. ask_user와 mcp_call을 action에 포함한다. 로컬 모델은 실행 및 trajectory monitor로 학습되며 오류 요약과 공통 메모리로 cloud에 handoff한다. 규칙·MLLM의 hybrid verifier는 학습용 평가기 권한이다.

## Evaluation

§2–3을 검토했다. 235B-A22B의 AndroidWorld 76.7%, MobileWorld 41.7%; 8B는 각각 70.7%, 24.9%다. MobileWorld overall에는 GUI 외 사용자 대화·MCP가 포함된다. 8B online RL은 64.7→70.7%, 표준 GRPO는 +1.8pp이고 강화된 curriculum/replay/repetition 처리는 +6.0pp다. 32→512 parallel 환경 및 15→50 step budget 확대가 이득을 준다. 학습 verifier의 인간 일치 83%는 task SR과 다르다. native model과 device–cloud system의 점수·호출 비용도 분리해야 한다.

