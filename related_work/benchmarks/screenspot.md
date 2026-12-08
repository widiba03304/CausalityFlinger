# ScreenSpot — SeeClick 논문에서 제안한 GUI grounding benchmark

- 원문: [논문 본문](https://arxiv.org/html/2401.10935v2)
- 읽은 판본: SeeClick, arXiv:2401.10935v2 (2024-02-23)
- 분류: 정적 grounding · mobile/desktop/web
- 정리일: 2026-12-06

## Summary

자연어로 지정한 UI 요소의 화면 위치를 찾는 benchmark다. 독립 논문이 아니라 SeeClick 논문의 §4에서 제안되었다. 화면에서 목표 요소를 찾는 능력을 여러 단계의 계획·실행 능력과 분리해 평가한다.

## Motivation

기존 GUI 평가에는 플랫폼별 구조화 데이터 의존과 오래된 Android 화면 편중이 있다. screenshot만으로 동작하는 agent를 비교하려면 최신 여러 플랫폼과 비텍스트 요소를 포함한 별도 grounding 검사가 필요하다.

## Problem

입력 screenshot과 지시에 대응하는 클릭 좌표를 예측한다. 모델 좌표가 사람이 지정한 정답 요소 bounding box 안에 들어오면 맞힌 것으로 평가한다.

## Challenges

텍스트가 없는 아이콘·widget은 의미를 추론해야 하며, 같은 모양도 문맥에 따라 기능이 다르다. 플랫폼 변화와 작은 요소의 위치 정밀도가 어렵고, 자연 이미지에서의 grounding 능력이 GUI에 그대로 이전되지 않는다.

## Solutions

600개 이상의 screenshot에 1,200개 이상의 지시·정답 영역을 붙인다. Android·iOS, Windows·macOS, web을 포함하고, text와 icon/widget을 따로 분류한다. 사람이 흔한 앱과 조작을 선택하고 기존 학습 자료와의 중복을 줄이는 방식으로 수집한다.

## Evaluation

§4–5.1, Table 1 기준 SeeClick의 전체 click accuracy는 **53.4%**, CogAgent는 47.4%, GPT-4V는 16.2%다. SeeClick 모바일 부분의 text는 78.0%, icon/widget은 52.0%다. 전체 평균은 Android 전용 성능이 아니며, task success·앱 조작·복구를 평가하지 않는다. 이후 ScreenSpot-v2나 Pro 결과와 버전을 구분한다.

프로젝트 연결: 동일 planner가 고른 요소를 픽셀로 찾는 과정과 접근성 ID로 찾는 과정을 비교할 때 적합하다. 전체 목표 성공은 AndroidWorld 같은 실행 평가를 별도로 사용한다.

