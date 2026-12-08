# M3A와 T3A — AndroidWorld의 multimodal/text baseline

- 원문: [논문 본문](https://arxiv.org/html/2405.14573v5)
- 읽은 판본: arXiv:2405.14573v5
- 분류: 접근성/시각 결합 · ReAct/Reflexion · 실행 이력
- 정리일: 2026-12-06

## Summary

AndroidWorld 논문의 M3A는 목표·화면·접근성 요소에서 행동을 생성하고, 행동 전후 상태를 비교해 요약을 다음 판단에 전달한다. T3A로 통용되는 text-only 변형은 접근성 표현을 이용한다. 독립 논문이 아니라 AndroidWorld의 agent 구성이다.

## Motivation

모바일 환경에서는 화면을 읽는 것뿐 아니라 행동의 효과를 확인하고 실수에서 복구해야 한다. 웹용 agent를 그대로 옮긴 성능과 Android에 맞춘 판단 루프의 차이를 확인한다.

## Problem

현재 상태에서 다음 행동을 고르고, 실행 후 기대한 변화가 있었는지 추론해 이후 계획을 수정한다. 시각·구조 관찰 및 reflection과 운영 지침의 효과를 비교한다.

## Challenges

정밀한 텍스트 편집·slider, long press, 스크롤 뒤 기억, 잘못된 입력의 복구가 어렵다. 시각적 변화가 없거나 완료 조건을 확인만 하면 되는 task에서도 잘못 판단한다.

## Solutions

ReAct식 행동 생성과 Reflexion식 사후 요약을 결합한다. raw screenshot·번호를 붙인 SoM screenshot·접근성 요소를 사용하며 요소 번호 또는 좌표로 JSON action을 낸다. 실제 행동과 이유, 전후 UI를 바탕으로 의도·성공/실패·원인·후속 권고를 요약해 history에 넣는다. M3A-Simple은 지침·reflection을 줄인 비교 조건이다.

## Evaluation

§4.1–4.3, Appendix E와 Table 3 기준 AndroidWorld에서 full M3A 계열 최고 **30.6%**, Simple은 **19.8%**다. SoM·multimodal이 접근성 text-only보다 항상 우수하지 않고, MobileMiniWoB++에서는 관찰 방식의 효과가 다르게 나타난다. 평균 task 시간은 multimodal 약 3.9분, text-only 약 2.5분이다. 수치는 원 논문의 모델·예산 기준이고 이후 같은 이름의 구현 결과와 구별한다.

프로젝트 연결: 이미 전후 관찰과 결과 요약을 수행하므로 '결과 검증을 처음 추가한다'는 비교는 부정확하다. 시각적으로 추론한 효과에 입력 전달·앱 처리·frame 근거를 추가하는 실험이 필요하다.

