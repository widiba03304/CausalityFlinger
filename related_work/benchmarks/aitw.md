# Android in the Wild — A Large-Scale Dataset for Android Device Control

- 원문: [논문 본문](https://arxiv.org/html/2307.10088v2)
- 읽은 판본: arXiv:2307.10088v2
- 분류: 정적 Android 시연 · BC/LLM baseline
- 정리일: 2026-12-06

## Summary

자연어 목표와 화면·행동을 연결한 대규모 Android 시연 데이터다. 715,142 episode, 30,378개 고유 지시, 5,689,993개 화면을 포함하며 Android 10–13과 8개 기기를 다룬다.

## Motivation

기존 데이터는 작거나 UI metadata와 요소 ID가 존재한다고 가정한다. 실제 사용처럼 픽셀에서 의미를 읽고 정밀한 gesture를 생성하며, 새 앱·OS·지시로 일반화할 수 있는 학습 자료가 필요하다.

## Problem

사용자 목표와 현재 화면에서 다음 행동을 예측하고, 언어·앱·OS의 분포 변화에도 정책이 유지되는지 측정한다. 행동 정답 일치와 실제 task 완료의 관계도 검토한다.

## Challenges

Canvas·WebView 등에서 구조 정보가 불충분하고 OCR·아이콘 탐지도 불완전하다. 같은 목표의 여러 올바른 경로, 반복 지시, gesture 정밀도와 후반부 오류 누적이 평가를 어렵게 한다.

## Solutions

사람의 emulator 조작을 기록하고 touch/lift를 시작·끝 좌표의 dual-point gesture로 압축한다. OCR·96종 아이콘 정보를 편의상 제공하며 tree를 필수 입력으로 삼지 않는다. 네 가지 다단계 subset과 hindsight relabeling으로 만든 Single subset, 표준·새 OS·새 subject/verb·새 domain split을 구성한다. Transformer BC의 이력 유무와 PaLM 2 prompting을 비교한다.

## Evaluation

§3–5, Tables 2–4 기준 BC-history는 표준 **73.1**, 새 Android 63.2, 새 domain 59.7의 partial action match를 보고한다. BC-single 표준은 68.7이다. tap은 거리/확장 bounding box, scroll은 주축 등으로 동등성을 판정하고 complete match는 모든 단계가 맞아야 한다. GoogleApps 표본을 사람도 판정해 대체 경로 때문에 complete match가 실제 성공보다 낮음을 확인한다. 기본 split은 episode-wise이므로 후속 논문의 instruction-wise split과 구별한다.

프로젝트 연결: 픽셀 파생 정보와 이력의 효과를 볼 수 있으나, 입력 전달·렌더링·실패 복구의 live 평가는 별도 환경이 필요하다.

