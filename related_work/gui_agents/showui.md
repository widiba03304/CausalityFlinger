# ShowUI: One Vision-Language-Action Model for GUI Visual Agent

- 원문: [논문 본문](https://arxiv.org/html/2411.17465v1)
- 읽은 판본: arXiv:2411.17465v1
- 분류: 경량 VLA·시각 token 절감·시각 이력
- 정리일: 2026-12-06

## Summary

Qwen2-VL-2B 기반 GUI VLA 모델이다. 시각 token 선택과 interleaved screenshot–action 학습으로 작은 모델의 grounding과 navigation을 개선한다.

## Motivation

GUI는 고해상도가 필요하지만 배경과 빈 공간이 많아 일반 이미지처럼 모든 patch를 동일하게 처리하면 비효율적이다. 작은 모델로 유용한 시각 제어를 달성하려 한다.

## Problem

위치 관계를 유지하며 중복 token을 줄이고 플랫폼별 행동·화면 이력을 하나의 학습 형식에 담아야 한다.

## Challenges

같은 배경의 token을 평균내면 positional 정보가 손상된다. 방대한 static text가 중요한 아이콘·기능 데이터보다 학습을 지배할 수도 있다.

## Solutions

RGB 유사 patch의 UI connected graph를 만들고 component 내 일부 token을 원래 position embedding과 함께 선택한다. grounding의 action–query와 navigation의 action–visual streaming을 구분한다. JSON 행동과 action README로 플랫폼 차이를 기술한다. 256K 수준의 선별 자료를 사용하며 과거 화면을 함께 학습한다.

## Evaluation

§2–3을 검토했다. ScreenSpot 약 75.1% grounding과 token 약 33% 절감/약 1.4배 가속을 보고한다. AITW·Mind2Web은 주로 offline 행동 평가이고 online MiniWoB zero-shot은 27.1%다. 이 수치는 Android 실기기 task SR이 아니다. visual history 유무 비교는 현재 화면만으로 부족한 경우를 보여준다. 논문 자체도 offline 학습만으로 online 복구·OOD 오류가 충분히 해결되지 않는다고 지적한다.

