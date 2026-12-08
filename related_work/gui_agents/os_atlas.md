# OS-Atlas: A Foundation Action Model for Generalist GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2410.23218v1)
- 읽은 판본: arXiv:2410.23218v1
- 분류: 다중 플랫폼 grounding·통일 행동 공간
- 정리일: 2026-12-06

## Summary

5개 플랫폼의 grounding 데이터로 OS-Atlas-Base를 학습하고 행동 데이터로 action model OS-Atlas를 만든다. grounder로 붙이는 모드와 직접 행동하는 모드를 모두 제안한다.

## Motivation

웹 데이터에 편중된 학습과 플랫폼마다 충돌하는 행동 명칭이 범용 GUI 정책의 일반화를 방해한다. desktop/mobile의 실제 구조 자료를 늘리려 한다.

## Problem

대규모 고품질 UI grounding corpus를 수집하고 서로 다른 데이터셋의 행동을 함께 학습할 수 있는 공통 표현으로 바꿔야 한다.

## Challenges

desktop 접근성 API가 OS마다 다르고 기존 ScreenSpot에도 annotation 오류가 있다. 플랫폼 특이 행동을 모두 없애면 기능이 제한되고 그대로 섞으면 모델이 혼동한다.

## Solutions

HTML과 각 OS의 a11y API·자동 탐색으로 2.3M 이상 screenshot/13M 요소를 수집한다. GPT-4o가 전후 화면에서 low-level instruction을 생성한다. click/type/scroll 공통 행동과 사용자 정의 custom action을 조합한다. 4B InternVL/7B Qwen2-VL을 사용한다. ScreenSpot의 약 11.32% 오류를 수정한 ScreenSpot-V2도 제공한다.

## Evaluation

§3–5를 검토했다. 7B Base의 원 ScreenSpot standard accuracy는 82.47%, GPT-4o planner 사용 조건은 85.14%다. V2와 원 ScreenSpot 결과는 별도다. 행동 평가는 AndroidControl, GUI-Odyssey 등에서 주로 주어진 screenshot의 step type/grounding/SR을 측정한다. 여기서 SR은 episode task completion이 아니다. OOD action 평가라도 grounding pretrain에 해당 corpus의 일부가 포함될 수 있으므로 모든 의미의 데이터 비노출로 해석하지 않아야 한다. web-only 대 cross-platform ablation은 학습 정보 다양성의 중요성을 보여준다.

