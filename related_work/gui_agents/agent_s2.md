# Agent S2: A Compositional Generalist-Specialist Framework for Computer Use

- 원문: [논문 본문](https://arxiv.org/html/2504.00906v1)
- 읽은 판본: arXiv:2504.00906v1
- 분류: 범용 computer use·계층 계획·grounding 전문가
- 정리일: 2026-12-06

## Summary

Manager와 Worker가 의미 수준의 계획을 맡고 시각·텍스트·구조화 grounding 전문가가 실제 대상을 찾는다. desktop 중심 시스템을 AndroidWorld에도 적용한다.

## Motivation

일반 모델의 계획 능력과 전문 모델의 정확한 위치 지정 능력을 조합하면 하나의 모델이 모두 처리할 때의 병목을 줄일 수 있다고 본다.

## Problem

장기 업무 중 새 관측에 맞게 계획을 갱신하고 자연어 행동을 해당 영역에 적합한 실제 제어로 연결해야 한다.

## Challenges

픽셀 클릭, 글자 경계 선택, spreadsheet 갱신은 서로 다른 grounding을 요구한다. 최초 계획을 고정하면 뒤에서 얻은 정보에 대응하지 못한다.

## Solutions

Worker가 UI-TARS visual grounder, Tesseract OCR textual grounder, UNO structural interface 중 선택한다. Manager는 하위 목표 완료 때마다 남은 계획을 갱신한다. Agent S의 과거 interaction 지식과 contextual web knowledge도 활용한다. screenshot 기반 관측이라도 구조화 spreadsheet 갱신은 추가 행동 인터페이스이며 단순 pixel-only 제어와 구분해야 한다.

## Evaluation

§3–4를 검토했다. OSWorld 369개, WindowsAgentArena 154개, AndroidWorld 116개 task로 평가한다. AndroidWorld 보고 SR은 54.3%다. desktop의 15/50-step 비교와 65개 OSWorld subset ablation이 핵심 분석이며, 그 효과를 모바일에서 직접 검증한 것으로 해석하면 안 된다. backbone과 grounding model이 모두 성능에 영향을 준다. 프로젝트에서는 planner를 고정하고 grounder와 구조·텍스트 관측을 교체하는 비교 설계에 참고할 수 있다.

