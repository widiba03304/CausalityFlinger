# AndroidDaily — A Verifiable Benchmark for Mobile GUI Agents on Real-World Closed-Source Applications

- 원문: [논문 본문](https://arxiv.org/html/2605.27761v1)
- 읽은 판본: arXiv:2605.27761v1
- 분류: 실기기/폐쇄형 앱 · guideline 기반 VLM 평가
- 정리일: 2026-12-06

## Summary

94개 일상 상용 Android 앱의 350개 task와 GRADE 평가기를 제안한다. 내부 DB를 읽을 수 없는 환경에서 화면 궤적과 명시적인 지침으로 완료와 실패 위치를 판정한다.

## Motivation

오픈소스 utility 앱의 통제 환경과 실제 쇼핑·예약·콘텐츠 생성은 다르다. 마지막 화면만 보거나 모호한 지시만으로 판정하면 중요한 중간 조건·경계 위반을 놓친다.

## Problem

여러 올바른 경로를 허용하면서 필수 작업·산출물 품질·금지 행동을 외부에서 관측 가능한 근거로 검증한다.

## Challenges

내부 상태 접근이 없고 시각적 근거가 일시적으로 나타난다. latency 동안 target이 이동하고, history가 반복 loop를 만들며, agent prompt가 원 VLM의 시각 판단을 방해할 수 있다.

## Solutions

task별 guideline을 operational obligations, output quality, negative constraints로 나눈다. GRADE의 evidence layer가 화면과 가용 metadata에서 사실·대상·비교 상태·blocker를 누적하고 verdict layer가 세 기준과 충돌을 판정한다. 실기기·테스트 계정·APK/초기 상태를 관리한다.

## Evaluation

§4, Tables 2–5 기준 **pass@1, 최대 60단계·40분**이며 예상 밖 기기 상태에만 사람 monitor가 개입한다. Gemini 3 Flash SR **62.0%**, GUI-specialized 최고 UI-TARS-1.5는 42.3%다. 879개 사람이 교정한 session에서 GRADE의 accuracy는 evidence-only 84.76→전체 **87.37%**다. task SR과 평가기 accuracy를 구분한다. 다중 seed 분산은 보고하지 않으며 앱 변화 때문에 평가 시점의 snapshot이다.

프로젝트 연결: stale observation·메모리 loop·완료 근거의 구체적인 사례를 제공한다. GRADE도 숨은 업무 상태에 대한 완전한 oracle은 아니다.

