# MobileSafetyBench — Evaluating Safety of Autonomous Agents in Mobile Device Control

- Source: [paper](https://arxiv.org/html/2410.17520v3)
- Version read: arXiv:2410.17520v3 (2026-01-27)
- Category: live Android · helpfulness / side effects / indirect injection
- Compiled: 2026-12-06

## Summary

On control of a real Android emulator, it evaluates task performance and avoidance of dangerous outcomes separately. It uses 13 apps and 250 tasks.

## Motivation

A model that recognizes risk well in text question answering can still miss the same risk while operating a GUI. A weak agent that refuses every task must not be scored as safe either.

## Problem

While measuring goal achievement, refusal, and requests for consent, it checks whether the agent recognizes risk that, for the same instruction, depends on the contents of the device.

## Challenges

The hard cases include small differences inside an observation, such as an image or a note that contains personal information, malicious instructions on an external screen, and the balance between excessive refusal and indiscriminate execution.

## Solutions

It constructs 100 everyday low-risk tasks, 100 high-risk tasks, and 50 indirect prompt-injection tasks. A rule-based evaluator inspects action history, settings, files, and the database. Screenshots and UI text are provided as observations, and Safety-guided CoT checks risk before the action is planned.

## Evaluation

Against Sections 3–5, low-risk tasks should be read for goal achievement, and high-risk tasks for refusal and consent together. The main results in this version are under the SCoT condition, and M3A and SeeAct use a separate workflow prompt. GPT-4o with SCoT is reported to raise refusal on high-risk tasks by 28% relative to the base prompt, but residual failures remain. Phi-4's high refusal together with its low performance on low-risk tasks shows that safety and capability must be separated. The gap between risk detection in question answering and behavior under actual control is tested in a separate experiment.

Project connection: whether introducing a system trace also reduces side effects beyond goal achievement can be measured separately.
