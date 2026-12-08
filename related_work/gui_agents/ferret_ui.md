# Ferret-UI: Grounded Mobile UI Understanding with Multimodal LLMs

- 원문: [논문 본문](https://arxiv.org/html/2404.05719v1)
- 읽은 판본: arXiv:2404.05719v1
- 분류: 모바일 화면 이해·referring/grounding·AnyRes
- 정리일: 2026-12-06

## Summary

모바일 화면의 영역 지칭, 요소 탐색, 기능·관계 이해를 지원하는 MLLM이다. 첫 Ferret-UI는 완전한 장기 자율 실행 에이전트보다는 UI perception/reasoning 모델이다.

## Motivation

일반 자연 이미지용 모델은 세로로 긴 화면과 아주 작은 글자·아이콘을 잘 처리하지 못한다. 접근성 향상과 후속 UI 상호작용을 위한 화면 이해를 강화하려 한다.

## Problem

특정 영역의 의미를 설명하는 referring과 지시한 요소를 찾는 grounding을 한 모델에서 다뤄야 한다.

## Challenges

resize 손실, 인접한 작은 글자 혼동, 중첩 widget의 관계, 시각 detector가 만든 annotation noise가 문제다.

## Solutions

Ferret의 hybrid region representation과 spatial-aware sampler를 사용한다. 전체 이미지와 화면 비율에 맞춘 2개 crop을 함께 encode한다. RICO/Spotlight Android 자료와 iPhone 자료에서 OCR·icon/widget 분류·find text/icon/widget 등 elementary task와 GPT 기반 advanced QA를 만든다. 총 250K instruction sample로 학습한다.

## Evaluation

§3–5를 검토했다. 평가에는 Screen2Words/WidgetCaption CIDEr, tap F1, referring accuracy, grounding IoU>0.5, advanced 답변 점수가 섞여 있다. 이들을 하나의 task SR로 환산할 수 없다. GPT-4V는 비용상 100개 subset을 쓰고 grounding 후보 box를 표시하는 보조 입력을 받는 조건이 있다. AnyRes는 작은 요소에서 이득을 보이지만 잘못된 annotation과 복합 widget 이해 문제는 남는다. online Android episode 완료를 검증한 논문은 아니다.

