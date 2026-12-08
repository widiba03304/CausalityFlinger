# CogAgent: A Visual Language Model for GUI Agents

- 원문: [논문 본문](https://arxiv.org/html/2312.08914v3)
- 읽은 판본: arXiv:2312.08914v3
- 분류: 고해상도 시각 이해·GUI 행동 모델
- 정리일: 2026-12-06

## Summary

18B VLM으로 작은 글자와 UI 요소를 읽고 screenshot에서 직접 행동을 예측한다. 일반 VQA와 GUI navigation을 함께 다루며 후속 CogAgent-9B 제품과 원 논문의 18B 모델을 구분해야 한다.

## Motivation

일반 이미지용 저해상도 VLM은 GUI의 조밀한 텍스트와 작은 아이콘을 보존하지 못한다. HTML/VH 없이도 화면을 읽을 수 있는 모델을 만들려 한다.

## Problem

전체 이미지를 높은 해상도로 처리할 때 커지는 계산·메모리 비용을 억제하면서 좌표 grounding과 텍스트 인식을 강화해야 한다.

## Challenges

시각 token을 단순히 늘리면 decoder self-attention 비용이 급증한다. 일반 시각 이해 능력과 GUI 특화 능력을 동시에 유지하고 플랫폼별 행동도 배워야 한다.

## Solutions

CogVLM 기반 저해상도 경로에 1120×1120 고해상도 encoder와 cross-attention 경로를 추가한다. 작은 high-res feature 차원으로 세부 정보를 주입한다. 합성 문자·OCR·문서·grounding·웹 UI 데이터로 pretrain하고 GUI 궤적에 행동 예측을 학습한다. 프로젝트에서는 내부 스택 정보를 추가하기 전 시각 해상도 손실 자체를 통제할 필요성을 보여준다.

## Evaluation

§2–4를 검토했다. Mind2Web의 step SR 및 AITW의 next-action matching을 평가하고, AITW에서는 subset을 통합 학습하되 큰 GoogleApps subset을 downsample한다. Auto-UI 대비 overall +2.61pp를 보고한다. 이 결과는 실제 기기에서 새로운 다단계 업무를 완료한 online SR이 아니다. architecture/data ablation은 고해상도 경로가 적은 FLOPs로 이득을 주는지 확인한다. 여러 유효 행동 때문에 정답 일치율이 실제 가능 행동을 배제할 수 있음을 자체 오류 재검토에서도 지적한다.

