# Ferret-UI 2: Mastering Universal User Interface Understanding Across Platforms

- 원문: [논문 본문](https://arxiv.org/html/2410.18967v2)
- 읽은 판본: arXiv:2410.18967v2
- 분류: 다중 플랫폼 UI 이해·고품질 구조 annotation
- 정리일: 2026-12-06

## Summary

Ferret-UI를 iPhone, Android, iPad, Web, AppleTV로 확장한다. 더 정확한 요소 annotation과 adaptive 고해상도 분할이 핵심이다.

## Motivation

첫 모델의 detector 기반 label 오류와 모바일 중심 범위가 플랫폼 일반화를 제한한다. 다양한 화면 유형의 이해를 개선하려 한다.

## Problem

서로 다른 label 체계와 화면 비율·크기, 플랫폼별 데이터 규모를 통일해야 한다. 입력한 영역을 설명하는 referring과 지시한 요소의 위치를 찾는 grounding을 동일한 모델에서 지원하는 것이 목표다.

## Challenges

작은 플랫폼의 데이터 부족, OCR 오류, 중첩 영역의 모호함, 이미지 분할 때의 해상도와 token 비용이 문제다.

## Solutions

사람 annotation과 DOM/RICO 구조에서 box를 확보해 13개 widget class로 매핑한다. elementary/advanced task를 만들고 GPT-4o용 색·corner SoM으로 생성 품질을 높인다. CLIP의 global/local feature와 adaptive N-gridding, region sampler를 사용한다. Vicuna-13B/Llama3-8B/Gemma-2B를 비교한다.

## Evaluation

§3–4를 검토했다. 5개 플랫폼×9개 task type의 45개 benchmark 구성과 GUIDE/GUI-World를 평가한다. Llama3-8B의 advanced GPT-4o score 89.73, GUIDE IoU 55.78은 답변/영역 정합 지표다. 89.73% 자율 업무 성공으로 읽으면 안 된다. advanced 평가에는 생성에 쓰인 모델 계열의 judge가 포함된다. 비ASCII 문자가 5%를 넘는 화면을 제거하므로 다국어 앱 일반화 근거도 제한적이다.

