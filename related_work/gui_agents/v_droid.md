# V-Droid: Advancing Mobile GUI Agent Through Generative Verifiers

- 원문: [논문 본문](https://chrisplus.me/assets/pdf/mobicom26-vdroid.pdf)
- 읽은 판본: MobiCom 2026 출판 PDF; DOI 10.1145/3795866.3796681
- 분류: 접근성 XML·유한 후보 행동·선호 학습 verifier
- 정리일: 2026-12-06

## Summary

다음 행동을 긴 텍스트로 생성하는 대신 현재 UI에서 가능한 행동을 열거하고 작은 verifier로 점수화한다. 상위 후보를 고른 뒤 필요한 문자열만 보충해 실행한다.

## Motivation

작은 모델의 직접 생성은 행동과 좌표를 함께 맞히기 어렵고 decoding 지연이 크다. 비교·선택이 생성보다 쉬운 구조를 활용하려 한다.

## Problem

실제 실행 가능한 후보를 빠짐없이 구성하고 목표에 유리한 후보를 확실하게 구별하며 verifier 학습용 preference 데이터를 모아야 한다.

## Challenges

접근성에 없는 요소는 후보에서 빠지고 연속 제스처를 이산 목록으로 제한하면 표현력이 줄어든다. 학습하지 않은 Yes 확률은 행동 효용과 맞지 않고 여러 후보의 점수가 비슷할 수 있다.

## Solutions

Accessibility XML의 clickable/long-clickable/scrollable/editable 노드를 후보로 바꾸고 home/back/wait/open/complete 등을 보완한다. Llama-3.1-8B 기반 verifier에 P3 pairwise process preference를 학습한다. batch prefill와 prefix KV cache로 후보 점수를 계산하고 input/open/answer는 별도 completion을 한다. 잘못된 상태의 reverse action과 entropy 기반 사람 개입으로 90개 이상 앱/110K pair까지 확장한다.

## Evaluation

§3–6을 검토했다. AndroidWorld 59.5%, AndroidLab 38.3%, MobileAgentBench 49.0% SR을 보고한다. 0.7초는 decision latency이고 전체 단계는 4.3초이며 두 4090의 측정 조건이다. 지연은 20개 표본 task에서 측정하고 baseline SR은 각 원 논문 보고를 재사용한다. AndroidWorld는 in-domain, 나머지 둘은 학습에서 앱을 제외한 OOD로 설계한다. 이 verifier는 후보 행동의 사전 점수기이며 실제 실행 후 성공을 확인하는 독립 평가기가 아니다. 불완전한 접근성과 이미지 이해 한계가 주요 잔여 실패다.

