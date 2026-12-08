# AutoGLM: Autonomous Foundation Agents for GUIs

- 원문: [논문 본문](https://arxiv.org/html/2411.00820v1)
- 읽은 판본: arXiv:2411.00820v1
- 분류: planning-grounding 분리·curriculum RL
- 정리일: 2026-12-06

## Summary

Web과 Android를 사용하는 foundation agent의 설계 원리를 정리한 기술 보고서다. 자연어 중간 행동 표현으로 계획과 grounding을 분리하고 self-evolving online curriculum RL을 제안한다.

## Motivation

일반 모델은 장기 계획과 정밀한 요소 식별에 동시에 약하며, 성공 시연만 모방하면 실패 상태에서 회복하는 경험이 부족하다.

## Problem

grounding 데이터를 독립적으로 확장하고 실제 상호작용에서 정책을 개선할 수 있는 task·reward·training 절차를 구성해야 한다.

## Challenges

온라인 환경 sampling 비용, 적절한 난도의 task 부족, 커리큘럼 변화에 따른 policy drift, 일반 목표를 판정하는 reward model이 문제다.

## Solutions

planner가 좌표 대신 '우측 하단 Submit 버튼' 같은 중간 설명을 출력하고 전문 grounder가 좌표를 찾는다. WebRL은 실패 지시를 변형하고 critic filtering, KL 제약, confidence 기반 replay로 curriculum을 갱신한다. 이 RL 상세는 주로 웹 환경에서 설명되므로 Android 학습 구성까지 모두 동일하다고 추정하면 안 된다.

## Evaluation

§2–3을 검토했다. AndroidLab SR 36.2%와 별도 7개 중국 앱의 빈번 업무 인간 평가를 보고한다. 약 89.7%라는 실용 업무 수치는 AndroidLab과 다른 지시·앱·장치·판정 조건이다. 물리 기기 실험에 AccessibilityService 구현을 사용한다는 사실만으로 모델이 전체 접근성 트리를 관측했다고 단정할 수 없다. 초기 보고서라 데이터·학습·평가 세부의 공개 범위가 제한적이며, 후속 AutoGLM-Phone과 원 모델도 구분해야 한다.

