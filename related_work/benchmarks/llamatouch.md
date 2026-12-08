# LlamaTouch — A Faithful and Scalable Testbed for Mobile UI Task Automation

- 원문: [논문 본문](https://arxiv.org/html/2404.16054v2)
- 읽은 판본: arXiv:2404.16054v2
- 분류: live 실행 · essential-state annotation · 평가기
- 정리일: 2026-12-06

## Summary

에이전트 실행이 사람이 지정한 필수 앱·시스템 상태들을 통과했는지 확인하는 testbed다. 57개 앱의 496개 task와 네 agent를 제공하며, 참조 행동을 그대로 따라야 한다는 제약을 줄인다.

## Motivation

정답 행동 순서 하나에 맞추면 올바른 다른 경로와 오류 복구를 실패로 판정한다. 사람 판정은 비용과 재현성 문제가 있어 상태 중심 자동 평가가 필요하다.

## Problem

동적 화면 내용과 실행 경로 차이를 허용하면서 task의 핵심 결과는 정확하게 검증한다. agent 능력과 평가기의 정확도를 서로 다른 측정값으로 다룬다.

## Challenges

화면 전체 유사도는 중요한 텍스트 한 글자 차이를 놓치고 exact screenshot 비교는 동적 콘텐츠에 취약하다. 필수 상태 annotation도 특정 경로를 과도하게 요구할 수 있으며 VH가 없는 UI를 다루기 어렵다.

## Solutions

AgentEnv가 screenshot·VH·activity·행동·일부 시스템 상태를 기록한다. annotator가 화면과 요소 단위 primitive로 필수 상태를 지정하며, fuzzy screen/text matching과 exact component/action/system matching을 계층적으로 적용한다. task 중 102개는 AITW에서, 394개는 새로 구성한다.

## Evaluation

§4–6, Tables 6–10 기준 Android 12 emulator와 필요시 Android 14 Pixel 5에서 실행한다. 사람 판정을 정답으로 사용하며, 전체 task에서 낮은 성공 비중 때문에 action-match evaluator도 겉보기 높은 accuracy를 가질 수 있다. **사람이 성공으로 판정한 실행 subset에서 LlamaTouch의 평균 판정 정확도가 약 79%**이고, 전체 evaluator accuracy와 다른 수치다. AppAgent는 사전 문서 탐색 없이 비교했다. VH 의존과 annotation의 경로 편향이 한계다.

프로젝트 연결: trace에 입력·frame 근거를 추가하더라도 실제 업무 결과와 판정기 정확도를 별도로 검증해야 한다.

