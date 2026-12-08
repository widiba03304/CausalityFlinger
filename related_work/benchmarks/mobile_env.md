# Mobile-Env: Building Qualified Evaluation Benchmarks for LLM-GUI Interaction

- Source: [paper](https://arxiv.org/html/2305.08144v4)
- Version read: arXiv:2305.08144v4, 2024-06-13
- Category: Android evaluation toolkit and replay of fixed web content
- Compiled: 2026-12-06

## Summary

A toolkit that hosts real Android apps and can evaluate outcome state, intermediate reward, and extra instructions issued during execution. It provides 74 tasks that depend on the public internet and 150 WikiHow tasks whose web resources are frozen.

## Motivation

A path that differs from the gold trajectory can still be a success, and if live server content changes, the difficulty of the same instruction changes. The aim is to secure a trustworthy outcome judgment together with reproducible execution conditions.

## Problem

The online dependencies of public apps must be controlled, and the goal state must be judged from several kinds of system signals. Multi-instruction settings, in which the user's intent is made concrete during execution, must also be supported.

## Challenges

App certificate pinning interferes with resource replay. A single log, or a single final screen, cannot judge every goal, and changing app state for the sake of evaluation contaminates the execution itself.

## Solutions

On an AndroidEnv-family interface it provides screenshot and VH XML, TOUCH, LIFT, and TEXT, and a user-response action. Initialization, signals, and rewards are declared in a task protobuf. Screen text, the VH, system logs, and response signals are combined with AND, OR, and ordering conditions, and intermediate state is watched in a listener style. It replays 107,448 WikiHow pages and 856,045 resources. The toolkit is useful for separating this project's observation signals from signals reserved for the evaluator.

## Evaluation

Sections 3–5 were reviewed. The text agent receives the VH converted to HTML, and the VLM receives a screenshot or SoM. Success rate on the public tasks is 43.24% for GPT-4, 40.54% for LLaMA-3-70B, and 3.04% for GPT-4V. On the full frozen WikiHow set, LLaMA-3-70B reaches 47.33%; on a 40-task subset for VLMs, GPT-4V with SoM and two examples reaches 10.00%. These figures must not be mixed as if they came from the same evaluation set. Controllability from frozen content and variability of the live internet are different conditions, and the VLM results from that period cannot be generalized to the level of current models.
