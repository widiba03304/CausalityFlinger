# VenusBench-Mobile — A Challenging and User-Centric Benchmark for Mobile GUI Agents with Capability Diagnostics

- Source: [paper](https://arxiv.org/html/2604.06182v1)
- Version read: arXiv:2604.06182v1
- Category: live Android · user intent / capability taxonomy · stability
- Compiled: 2026-12-06

## Summary

It builds a base of 149 tasks across 27 apps, plus 80 additional variants of 20 representative tasks. Performance is analyzed by tasks organized around user intent and by a Perception/Understanding/Decision/Action/Memory (PUDAM) taxonomy.

## Motivation

Tasks grouped by app function, and an overall success rate, do not sufficiently reveal the cooperation, exploration, ambiguity resolution, and recovery from interruption that users want, or the causes of failure.

## Problem

It evaluates execution ability and repeat stability on complex requests centered on user intent, and on environment variants. It looks at the capability level required by the tasks on which agents fail.

## Challenges

Real-time change in the GUI, retention of information across several screens, conflicting requests, and precise drawing and real-time action are difficult. A single task demands several capabilities at once, so performance by category must not be read as establishing a cause.

## Solutions

AndroidWorld is extended with 7 apps, noise injection, and multi-round dialogue. Success is verified from OS state, or, for semantic tasks, by an MLLM judge. Each task is annotated with five capabilities and a difficulty, and variants are created for Chinese, instruction phrasing, dark mode, and tablet form. Execution comparisons are screenshot-based, and some models use a planner together with the UI-Venus grounder.

## Evaluation

Against Section 4 and Tables 3–5, the best primary success rate is **36.9%** for the Gemini-3-Pro family. Stability Pass Rate is the fraction of tasks that **succeed on the base version and on all four variants**; the best is 15%, and many agents score 0%. That figure must not be read as saying that the individual success rate on every variant is 0. Output-token cost is also distinguished from wall-clock cost and input-token cost. Per-PUDAM task success rates are a useful diagnosis, but they are not a causal test of independent capabilities.

Project connection: a taxonomy reference for measuring which failures among perception, memory, and synchronization are improved by system evidence.
