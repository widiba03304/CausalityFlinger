# AppAgent: Multimodal Agents as Smartphone Users

- 원문: [논문 본문](https://arxiv.org/html/2312.13771v3)
- 읽은 판본: arXiv:2312.13771v3
- 분류: screenshot+XML 식별·탐색 문서
- 정리일: 2026-12-06

## Summary

앱을 직접 탐색하거나 사람 시연을 관찰해 UI 요소의 기능 문서를 만든 뒤 그 문서를 참고해 지시를 수행하는 GPT-4 기반 시스템이다.

## Motivation

일반 VLM이 화면을 이해해도 앱마다 다른 사용 절차와 요소의 실제 효과를 알기 어렵다. 별도 앱 API 없이 경험으로 사용법을 획득하려 한다.

## Problem

과거 상호작용에서 요소별 기능을 축적하고 현재 화면에 맞는 설명을 제공해 안정적인 행동으로 연결해야 한다.

## Challenges

VLM의 정확한 좌표 출력이 어렵고 무관한 화면을 무작위로 탐색하면 비용이 커진다. 이미지 편집처럼 성공의 의미가 주관적인 업무도 존재한다.

## Solutions

환경은 screenshot과 interactive element XML을 받아 식별자를 만들고 화면에 표시한다. 따라서 raw screenshot-only 조건과 구별해야 한다. 탭·long press·swipe·text 등의 함수를 사용한다. 행동 전후 화면에서 효과를 문서화하고 deployment에서는 관측·추론·행동·이력 요약을 반복한다. 사람 시연은 탐색 범위를 핵심 기능으로 제한한다.

## Evaluation

§3–4를 검토했다. 총 10개 앱을 다루지만 정량 SR은 Lightroom을 제외한 9개 앱의 45개 task에 대해 보고한다. 탐색은 최대 40단계, 실행 평가는 10단계다. 단순 action space와 자동/시연 문서를 단계적으로 비교해 이득을 확인한다. Lightroom은 5개 이미지의 주관적 품질 순위로 따로 평가하며 SR과 합쳐서는 안 된다. 후속 벤치마크의 AppAgent 재현이 사전 탐색을 생략하는 경우 원래 시스템과 입력 정보가 달라진다.

