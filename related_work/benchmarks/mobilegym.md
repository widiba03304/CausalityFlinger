# MobileGym: A Verifiable and Highly Parallel Simulation Platform for Mobile GUI Agent Research

- Source: [paper](https://arxiv.org/html/2605.26114v3)
- Version read: arXiv:2605.26114v3, 2026-09-23
- Category: browser-based mobile simulator and verifiable RL
- Compiled: 2026-12-06

## Summary

A lightweight environment that implements Android-like interaction in the browser. It provides 28 apps and 416 task templates (160 for training / 256 for evaluation), and deterministically checks initialization, branching, success, and side effects from JSON state.

## Motivation

Real commercial apps make server state hard to read or roll back, and they are expensive for large-scale parallel RL. The aim is for researchers to control state completely while preserving the screens the agent sees and the meaning of its actions.

## Problem

One platform must provide reproducible initial states, correctness judgments, parallel rollouts of the same state, and safe recovery from failure.

## Challenges

Meaningful task depth and cross-app handoff must be implemented without replicating commercial backends. Free-text judgment of answers to queries, and changes outside the goal, must also be handled reliably.

## Solutions

World Data, a per-episode Runtime Overlay, and the OS Runtime are separated. A declarative screen state machine and 17 Playwright-based actions are used, and only a screenshot is exposed to the agent. Queries are submitted through a typed AnswerSheet form. Besides SR, the environment measures Progress, False Complete, Overdue Termination, and Unexpected Side Effects. The full JSON state is an evaluator privilege; supplying it as an observation is a separate information condition.

## Evaluation

Sections 3–5 were reviewed. Evaluation SR across the nine models ranges from 9.4% to 58.8%; Qwen3-VL-4B goes from 9.4% to 22.2% after GRPO. The 95.1% sim-to-real gain retention is the figure for a subset of 59 signal tasks selected by simulator results before and after training (real device 32.2→72.9%, simulator 33.9→76.7%). It cannot be generalized to real-device verification of all 256 tasks. The number of repetitions also differs by model: four runs for public models and one run for some API models. The real Android input and compositor stack, server latency, policies, and changes in recommendations are not reproduced.
