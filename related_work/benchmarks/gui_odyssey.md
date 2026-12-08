# GUIOdyssey — A Comprehensive Dataset for Cross-App GUI Navigation on Mobile Devices

- 원문: [논문 본문](https://openaccess.thecvf.com/content/ICCV2025/papers/Lu_GUIOdyssey_A_Comprehensive_Dataset_for_Cross-App_GUI_Navigation_on_Mobile_ICCV_2025_paper.pdf)
- 읽은 판본: ICCV 2025 camera-ready
- 분류: 정적 cross-app 시연 · history 모델링
- 정리일: 2026-12-06

## Summary

8,334 episode·212개 앱·1,357개 앱 조합·6개 기기와 평균 15.3단계의 cross-app 데이터셋이다. semantic annotation과 history resampler를 사용하는 OdysseyAgent를 함께 제안한다.

## Motivation

여러 앱 사이의 정보 전달과 긴 작업은 단일 앱 시연만으로 충분히 학습하기 어렵다. 이전 화면·행동을 유지하면서도 추론 비용을 제한하는 방법이 필요하다.

## Problem

현재 화면·사용자 목표·과거 맥락에서 다음 행동을 예측하며 새 task·기기·앱으로 일반화한다. history의 어떤 표현이 성능에 기여하는지 분리한다.

## Challenges

긴 궤적은 오류를 누적시키고 screenshot token을 크게 늘린다. 좌표 이력만으로는 과거 의미를 파악하기 어렵고, 앱 전환 시 내용을 잊으면 이후 작업이 무너진다.

## Solutions

91개 고수준 template에서 앱·내용·문장 표현을 바꾸고 사람이 시연한다. GPT-4o가 low-level 지시와 화면 이해·과거 맥락·판단 이유를 생성한다. Qwen-VL에 학습 가능한 query와 cross-attention으로 과거 screenshot token을 압축하는 history resampler를 붙인다. action·screenshot·context의 단독/결합 ablation을 수행한다.

## Evaluation

§3–5, Tables 2–4 기준 semantic annotation을 학습한 OdysseyAgent의 Test-Random AMS는 HL **78.24**, LL **88.15**다. history가 없을 때 전체 AMS/SR 55.60/1.49에서 세 이력을 결합하면 66.84/6.32가 된다. 여기서 SR은 기록된 모든 행동을 맞히는 **offline episode match**다. 좌표 거리·SAM2 영역·scroll 방향·텍스트 유사도의 허용 기준을 쓰므로 live 성공률과 다르다. 초기 arXiv의 7,735 episode와 이 학회판을 구별한다.

프로젝트 연결: trace의 의미 요약이 raw 화면·행동 이력보다 유용한지 비교하는 가장 직접적인 데이터 연구 중 하나다.

