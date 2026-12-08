# AutoDroid-V2: Boosting SLM-based GUI Agents via Code Generation

- 원문: [논문 본문](https://arxiv.org/html/2412.18116v3)
- 읽은 판본: arXiv:2412.18116v3
- 분류: 앱 문서·SLM·다단계 코드 실행
- 정리일: 2026-12-06

## Summary

앱 문서를 이용해 로컬 작은 언어 모델이 매 단계 행동 대신 전체 업무 스크립트를 생성하게 한다. 의존성 정보를 가진 interpreter가 실제 GUI를 조작한다.

## Motivation

온디바이스 모델의 매 단계 추론은 느리고 비싸다. 정적인 앱 지식을 미리 구성하고 재사용하여 모바일 업무의 추론 호출을 줄이려 한다.

## Problem

실시간 관측을 매번 모델에 보내지 않으면서도 동적 UI를 다룰 수 있는 정확한 앱 문서와 실행 가능한 코드를 만들어야 한다.

## Challenges

UI 식별 속성이 바뀌고 메뉴 접근에는 선행 조건이 있다. 합성 코드가 문법적으로 맞아도 실제 실행에 실패할 수 있으며 문서가 너무 길면 지연이 증가한다.

## Solutions

탐색 traces를 기능·레이아웃 유사도로 합치고 UI 요소의 이름·기능·효과·XPath 우선순위 및 전후 의존성을 ETG로 기록한다. 서브그래프에서 task–script를 합성하고 sandbox validation/tree search로 선별해 Llama 계열 SLM을 SFT한다. runtime은 backward dependency로 누락된 경로를 보완하고 정적 prompt의 KV cache를 재사용한다.

## Evaluation

§3–4와 표2를 검토했다. DroidTask 158개와 실행 가능한 AITW subset 68개를 사용한다. DroidTask에서 조정된 8B는 54.4%, step-wise AutoDroid는 43.9%다. Snapdragon 조건의 task당 LLM inference latency는 669.2→46.3초로 줄지만 총 GUI 실행 시간과 같은 지표는 아니다. DroidTask 판정은 참조 행동이 실행 궤적의 subsequence인지, AITW subset은 LlamaTouch essential states인지로 정의된다. 앱 문서·탐색·합성 학습 비용을 별도로 고려해야 한다.

