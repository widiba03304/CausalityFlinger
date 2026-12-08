# AgentCPM-GUI: Building Mobile-Use Agents with Reinforcement Fine-Tuning

- Source: [full paper](https://arxiv.org/html/2506.01391v2)
- Version read: arXiv:2506.01391v2
- Category: 8B mobile model·compressed actions·GRPO
- Compiled: 2026-12-06

## Summary

A mobile GUI model that applies perception training, action SFT, and reinforcement fine-tuning in sequence to an 8B model based on MiniCPM-V. It proposes a short action representation that can be composed.

## Motivation

A small model suited to mobile must strengthen visual alignment, action consistency, and reasoning together. Verbose action outputs also increase latency and format errors.

## Problem

Diverse Chinese and English app data must be unified, and actions that match the goal must be learned while generation length is reduced.

## Challenges

After GUI-only training, reasoning can repeat and collapse during RL. Wrong actions in screen recordings, and duplicate trajectories, also contaminate the training signal.

## Solutions

POINT, TYPE, PRESS, and STATUS, together with direction and duration, are represented as compressed JSON, and composed actions are allowed. From more than 30 Chinese apps, 55K trajectories / 470K steps verified by humans are collected, and thoughts are augmented. A public English corpus and general multimodal SFT are mixed in. GRPO rewards format correctness and accuracy against the reference action and box, and training uses an asynchronous rollout system.

## Evaluation

§3–4 were reviewed. CAGUI is a Chinese-app grounding and action evaluation built from screenshot plus XML. It reports CAGUI action Type Match 96.9%, Exact Match 91.3%, and Bbox2Text 58.2%. TM and EM are offline step accuracy, not end-to-end task SR. Box-output baselines use IoU, while point models use a location judgment, so the metric conditions must also be checked. The OS-Atlas comparison on GUI-Odyssey uses different train and test splits, and the paper itself marks the comparison as not directly comparable.
