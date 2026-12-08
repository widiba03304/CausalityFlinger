# AitZ — Android in the Zoo: Chain-of-Action-Thought for GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2403.02713v2)
- 읽은 판본: arXiv:2403.02713v2
- 분류: 정적 Android 시연 · 화면/행동/결과 semantic annotation
- 정리일: 2026-12-06

## Summary

AITW를 정제하고 화면 설명·행동 추론·행동 설명·행동 결과의 CoAT annotation을 붙인 2,504 episode, 18,643 screen-action pair 데이터셋이다.

## Motivation

좌표와 행동 종류만으로는 이전 행동의 의미와 목표 진행을 이해하기 어렵다. 중간 상태와 결과를 명시적으로 설명하면 작은 모델도 더 일관되게 판단할 수 있는지 확인한다.

## Problem

현재 화면과 목표, 이전 행동의 의미를 연결해 다음 행동을 예측한다. 단순 history와 명시적인 상태·결과 설명, 출력에서 학습하는 추론의 기여를 분리한다.

## Challenges

AITW의 반복 지시와 잘못된 시연, 모델별 해상도·학습 데이터 차이가 비교를 어렵게 한다. 정답 행동·미래 화면으로 생성한 annotation을 실행 시 직접 얻는 정보처럼 제공하면 정보 누출이 생긴다.

## Solutions

지시별 균형 sampling과 사람이 확인한 성공 시연을 사용한다. GPT-4V가 Screen Description, Action Think, Next Action Description, Action Result를 생성하고 전문가가 수정한다. 화면 설명과 이전 결과는 입력, 현재 추론·행동 설명은 출력 감독으로 배치하는 ablation을 수행한다. 1,998 train/506 test episode로 나눈다.

## Evaluation

§4–5, Tables 4–6 기준 zero-shot CogAgent의 total action match는 **44.52→53.28**, AUTO-UI fine-tuning은 **34.46→47.69**다. Goal Progress는 첫 오류 이전까지의 상대적 진행을 측정하며 live 목표 완료율이 아니다. 이전 행동 결과가 종료 판단과 이력의 일관성에 도움이 되고, 모든 설명을 추가하는 것이 항상 유리하지는 않다. 모델 입력에 현재 Action Think를 직접 주는 실험과 그것을 출력하도록 학습하는 실험을 구별한다.

프로젝트 연결: 행동 후 결과를 요약하는 직접 선행연구다. 화면 비교로 생성한 설명과 OS에서 관측한 실행 사실을 비교하는 데 중요하다.

