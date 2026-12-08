# AndroidControl — On the Effects of Data Scale on UI Control Agents

- 원문: [논문 본문](https://arxiv.org/html/2406.03679v6)
- 읽은 판본: arXiv:2406.03679v6
- 분류: 정적 시연 · high/low 지시 · 데이터 규모/일반화
- 정리일: 2026-12-06

## Summary

15,283개 시연과 14,548개 고유 task, 833개 앱을 수집하고, 데이터 규모가 in-domain/OOD 및 high/low-level 지시 성능에 미치는 영향을 분석한다.

## Motivation

데이터를 더 모아 fine-tuning하는 것만으로 신뢰할 수 있는 UI agent를 만들 수 있는지 불명확하다. 계획 수립과 화면 grounding은 필요한 지식과 일반화 난도가 달라 둘을 나눠 측정해야 한다.

## Problem

전체 사용자 목표만 받는 HL 조건과 목표에 단계별 사람 지시까지 받는 LL 조건에서 다음 행동을 예측한다. 새로운 앱·task·앱 category에서 학습량 증가의 효과를 측정한다.

## Challenges

화면당 약 200개 요소의 긴 접근성 표현, 적은 task-step 오류의 전체 성공 저하, 앱별 UI 차이가 있다. 참조 화면의 offline 평가는 대체 경로와 스스로 복구하는 능력을 충분히 반영하지 못한다.

## Solutions

20명의 annotator가 실물 Pixel과 웹 조작 도구로 screenshot·접근성·행동·HL/LL 지시를 수집한다. 원 논문 agent는 이미지 대신 type/text/description/bounds/state의 접근성 표현과 이전 행동 이력을 사용한다. PaLM-2S LoRA의 학습량과 rank를 바꾸고 zero/few-shot과 비교한다. IDD와 app/task/category-unseen test를 구분하며 이 sub-split들은 겹칠 수 있다.

## Evaluation

§3–4, Tables 3–5 기준 train은 13,604 episode다. Random-500의 IDD에서 LT-all-r64는 HL **71.5%**, LL **86.6%** step accuracy다. full IDD의 동일 모델 수치는 70.8·83.2로 표본 조건을 구분한다. 학습량이 늘수록 OOD도 개선되지만 IDD와의 격차는 커진다. 95%/99%에 필요한 수백만 episode는 fitting의 외삽이며 실제 달성 결과가 아니다. 동일 모델 한 종류의 fine-tuning·offline 평가라는 한계가 있다.

프로젝트 연결: screenshot vs tree, HL vs LL을 나누는 핵심 기준이다. 원 논문의 접근성 baseline과 이후 visual-model 배포 프로토콜을 같은 조건이라고 취급하지 않는다.

