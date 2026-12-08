# AnyAppBench — Same Tasks, Different Apps: Why Mobile GUI Agents Fail to Generalize?

- 원문: [논문 본문](https://arxiv.org/html/2609.34139v1)
- 읽은 판본: arXiv:2609.34139v1
- 분류: live Android · 같은 목표/다른 앱 · sub-goal intervention
- 정리일: 2026-12-06

## Summary

목표와 semantic 성공 조건을 고정하고 앱만 바꿔 일반화를 측정한다. 10개 기능 범주, 100개 task template, 52개 앱, 520개 task–app pair를 제공한다.

## Motivation

기존 앱의 높은 점수가 목표 이해인지 그 앱 UI에 대한 익숙함인지 구별하기 어렵다. task와 앱을 함께 바꾸는 OOD 평가만으로는 원인을 분리할 수 없다.

## Problem

같은 목표가 새로운 동종 앱에서도 성공하는지, 앱 독립적인 sub-goal을 추가하면 격차가 줄어드는지 검증한다.

## Challenges

동일 목표라도 용어·구조·권한·저장 방식이 다르다. 실패를 planning/grounding으로 분류하는 VLM judge 자체에도 오류가 있어 성공 검증과 원인 판정을 분리해야 한다.

## Solutions

원래 AndroidWorld 앱 11개와 새 앱 41개를 고정하고, 각 task–app pair에 같은 목표를 검사하는 app별 verifier를 구현한다. 공통 six-primitive 실행기로 screenshot·filtered accessibility를 제공한다. C1은 지시만, C2는 화면·정답을 보지 않는 외부 generator의 동일 sub-goal을 추가한다. 실패 judge와 별도 judge·사람 annotation을 비교한다.

## Evaluation

§3–4 기준 13개 baseline을 다룬다. 11개 instruction-only agent의 equal-app 평균은 원 앱 **38.7%**, 새 앱 **27.3%**로 보고된다. C2 효과는 범주 묶음별 +3.2pp와 −3.5pp로 방향도 다르며 격차를 해소하지 못한다. C1 전체·C2 로컬 모델·사람 audit의 범위가 다르므로 분모를 합치지 않는다. sub-goal이 좋아져도 새 UI의 어디를 눌러야 하는 정보가 생기는 것은 아니다.

프로젝트 연결: 앱 메모리와 OS 수준 정보가 새 앱에 전이되는지를 통제해 볼 수 있다. 원인 judge label만으로 특정 정보의 인과 효과를 확정하지 않는다.

