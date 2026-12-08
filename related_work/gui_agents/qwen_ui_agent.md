# Qwen-UI-Agent Technical Report: Toward Next-Generation Real-World Centric Foundation GUI Agents

- Source: [full paper](https://arxiv.org/html/2607.28227v1)
- Version read: arXiv:2607.28227v1
- Category: real-device training·GUI/CLI/API·batched actions·external events
- Compiled: 2026-12-06

## Summary

As a successor to MAI-UI, it unifies real devices, desktop, web, and DeepSearch. It observes screenshots, CLI results, and API responses, emits several actions at once, and adds a notification-based proactive harness.

## Motivation

A single GUI loop built for benchmarks has trouble handling the variability of real devices and tasks that move across several tools and devices. The aim is to scale the environment, data, training, and harness together.

## Problem

It must support concurrent execution on real devices, automatic generation of tasks and verifiers, long-horizon policy training, and an appropriate choice between GUI and programmatic control.

## Challenges

Real network, account, and app failures are hard to distinguish from model failures. The training cost of long trajectories, interference across domains, excessive repetition and sensitive actions, and state changes in the middle of a batched action are the problems.

## Solutions

A redroid sandbox and physical-device virtual displays are operated together. An agent-driven data flywheel iterates over tasks, environments, verifiers, and failure analysis. Domain-expert SFT, model merging, action RL, and online RL are combined. gui, cli_command, api_call, and ask_user are unified, and a harness that starts a task from a notification keeps long-term context. The difference in privileges between the GUI-only mobile condition and the desktop condition in which CLI is allowed must be stated explicitly.

## Evaluation

§2–4 and the limitations were reviewed. The 27B MobileWorld **GUI-only subset** is 82.1% at 50 steps and 85.5% at 100 steps. This must not be read as SR on the full MobileWorld set of 201 tasks. The authors' own MobileWorld-Real is 409 tasks / 104 apps, with SR 92.2%; AndroidDaily is reported at 97.5%. Real devices use AutoJudge from five VLM judges and exclude env_error from the denominator. Agreement with 666 human-reviewed trajectories is 92.8%, so residual judgment error remains. Desktop GUI+CLI performance and mobile visual performance must also be separated. These figures are the paper authors' reports, and are not the result of an independent rerun with the same harness.
