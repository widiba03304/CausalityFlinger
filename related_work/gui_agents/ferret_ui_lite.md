# Ferret-UI Lite: Lessons from Building Small On-Device GUI Agents

- Source: [full paper](https://arxiv.org/html/2509.26539v1)
- Version read: arXiv:2509.26539v1
- Category: 3B visual execution model·synthetic data·zoom/RLVR
- Compiled: 2026-12-06

## Summary

It combines SFT with reinforcement learning from verifiable rewards so that a 3B model performs GUI grounding and actual navigation. It widens the scope, relative to the earlier Ferret-UI series, to include autonomous-execution evaluation.

## Motivation

It studies whether a small on-device model can also reach GUI ability close to that of a large model, given enough data and a suitable training design.

## Problem

Diverse public data and synthetic trajectories must be trained in one consistent action format, and precise location prediction for small elements must be improved.

## Challenges

Strictly imitating a single center of the ground-truth box overly restricts click locations that are actually valid. A small model's visual resolution and context budget are also limited.

## Solutions

The format is unified around point-centered annotation and 11 function-call actions. Offline and online synthetic navigation are added, and AnyRes is used. Grounding RL rewards every point inside the box, and it trains a zoom-in that enlarges the neighborhood of the first prediction and predicts again. Navigation uses action-type and parameter rewards.

## Evaluation

§2–4 were reviewed. It reports ScreenSpot-V2 91.6%, Pro 53.3%, and OSWorld-G 55.3%, and AndroidControl offline Low 86.6% / High 68.9%. AndroidWorld is a mean task SR of 28.0% over five runs, and is a different kind of result from the high grounding scores above. The base model is an internal 3B, so the backbone conditions are not the same as those of the public Qwen family. The goal of an on-device model, and the scope of latency and power verification for full execution on a real device, must also be examined separately.
