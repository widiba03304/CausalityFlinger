# MobileWorld — Benchmarking Autonomous Mobile Agents in Agent-User Interactive and MCP-Augmented Environments

- 원문: [논문 본문](https://arxiv.org/html/2512.19432v3)
- 읽은 판본: arXiv:2512.19432v3
- 분류: live Android · 긴 작업/여러 앱 · 사용자/MCP
- 정리일: 2026-12-06

## Summary

20개 앱의 201개 task에 GUI-only, 사용자 clarification, MCP 병용을 포함한다. self-hosted 앱과 백엔드를 통제해 복잡한 작업을 상태 기반으로 검증한다.

## Motivation

짧고 완전한 지시와 제한된 앱에서 높은 점수를 받아도 실사용의 모호성·긴 절차·외부 정보 활용 능력을 보장하지 못한다.

## Problem

여러 앱의 목표를 수행하면서 부족한 정보를 사용자에게 묻고 외부 도구를 GUI 행동과 조합하는 능력을 평가한다.

## Challenges

상용 앱의 인증·불투명한 backend, 긴 tool 응답에 의한 context overflow, 이미 처리한 항목을 잊는 문제, 잘못된 시간·장소 추론 등이 있다.

## Solutions

Mattermost 같은 production-grade 오픈소스 대체 앱과 Docker AVD·backend를 구성한다. 표준 GUI 행동에 ask_user·mcp_call을 추가하고, 빠진 정보를 보유한 LLM user simulator를 둔다. 답변·DB·로컬 파일·callback의 task별 검증을 사용한다. planner–executor baseline은 일반 VLM planner와 UI-Ins-7B grounder를 결합한다.

## Evaluation

§3–4, Tables 6–7 기준 최대 **50단계**에서 최고 framework는 **51.7%**, 최고 end-to-end 모델은 **20.9%**다. 모델별로 지원하지 않는 사용자/MCP task를 제외하거나 별도 처리하므로 compatible-task 범위와 전체 분모를 확인해야 한다. 보고한 평균 27.8단계와 AndroidWorld 14.3단계는 GPT-5 framework의 수행 조건이다. state 검증 채널과 agent의 실제 관찰·도구 권한을 분리한다.

프로젝트 연결: GUI trace에 없는 사용자 지식·외부 도구 정보와 실행 stack 신호를 다른 축으로 분리할 수 있다.

