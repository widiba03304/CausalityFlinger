# AndroidLab — Training and Systematic Benchmarking of Android Autonomous Agents

- 원문: [논문 본문](https://arxiv.org/html/2410.24024v2)
- 읽은 판본: arXiv:2410.24024v2
- 분류: live Android · XML/SoM · instruction tuning
- 정리일: 2026-12-06

## Summary

9개 앱의 138개 task를 재현 가능한 AVD에서 평가하고, XML 기반 LLM과 SoM 기반 multimodal 모델을 공통 행동 공간으로 비교하는 환경·benchmark·학습 데이터 연구다.

## Motivation

폐쇄형 모델 prompting에 편중된 기존 결과만으로는 공개 모델의 학습 효과와 관찰 방식 차이를 체계적으로 분석하기 어렵다.

## Problem

같은 UI 요소와 행동 종류를 제공하면서 text-only와 multimodal agent를 평가한다. 전체 목표와 sub-goal 달성, 불필요한 행동, 학습에 따른 개선을 함께 측정한다.

## Challenges

XML 추출이 동적 animation 때문에 멈출 수 있고 관찰 표현 길이도 크다. 마지막 화면 하나만 보면 지나간 sub-goal을 놓친다. 모델 성능을 modality·prompting·fine-tuning 효과와 혼동하기 쉽다.

## Solutions

압축 XML과 같은 요소에 번호를 붙인 SoM을 구축한다. 93개 operation task·45개 query task의 필수 페이지 상태를 검사하며, query 답은 LLM으로 비교한다. 앱 이력·시간·위치를 고정하고 offline 앱을 사용한다. annotation 도구는 AccessibilityService로 추출 시점을 제어한다. Android Instruct 전체 10.5K trace/94.3K step 중 benchmark 앱의 726 trace/6,208 step으로 모델을 학습한다.

## Evaluation

§3–5, Tables 1–3 기준 task는 대상 앱 안에서 시작하며 최대 **25단계**, 행동 후 3초 대기를 둔다. 최고 SR은 XML GPT-4-1106-preview와 SoM GPT-4o의 **31.16%**다. 학습 후 평균 SR은 LLM 4.59→21.50%, LMM 1.93→13.28%다. RRR은 사람보다 짧은 경로면 100을 넘을 수 있고, ROR의 화면 변화는 목표 진행과 동치가 아니다.

프로젝트 연결: 정보 modality를 비교할 때 행동 공간을 맞추는 설계와 관측 시점 통제의 직접 참고다.

