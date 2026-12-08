# SPA-Bench — A Comprehensive Benchmark for SmartPhone Agent Evaluation

- Source: [paper](https://arxiv.org/html/2410.15164v3)
- Version read: arXiv:2410.15164v3
- Category: live Android · multiple languages and apps · automatic evaluator
- Compiled: 2026-12-06

## Summary

It proposes 340 single-app and multi-app tasks in English and Chinese, a unified execution environment for 11 agents, and 7 metrics covering success, termination, time, and cost.

## Motivation

Existing evaluations center on a small number of agents and on English and system apps, and they lack scalable success judgment on dynamic apps and a comparison of real operating cost.

## Problem

Agents with different implementations are connected to a real emulator, and overall task performance and termination judgment are measured across diverse tasks. The benchmark also checks how closely the evaluator itself agrees with human judgment.

## Challenges

External server state cannot be rolled back by an emulator snapshot alone. A long trajectory across several apps is hard to judge all at once, and an agent may stop before success or keep acting after success. Each agent's prior knowledge and execution authority also differ.

## Solutions

For each language it creates 150 single-app tasks and 20 cross-app tasks, and records human golden steps and reference states. Single-app evaluation combines a coarse filter on key text with a GPT-4o fine judge. Multi-app evaluation splits the trajectory into subtasks confirmed by a person and judges them in order. Each worker isolates its emulator and agent, and snapshots are restored.

## Evaluation

Against Sections 5–6, Tables 2–3, and Appendices D–F, evaluator F1 is **0.926** for English single-app, **0.884** for Chinese, and **0.845** for cross-app. M3A reaches **64.0%** on English single-app, and cross-app success is **6/40** across the two languages combined. Because the original external-knowledge documents of AppAgent and AutoDroid were not fully used in this comparison, the results can differ from the best performance of the original systems. Step ratio is computed only on successful tasks and is affected by how a batch action is defined. Cleaning server data requires some manual work.

Project connection: a basis for separating an incorrect claim of completion from unnecessary waiting, and for measuring the length and the information quality of tree and OCR representations together.
