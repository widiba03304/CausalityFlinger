# MobileAgentBench — An Efficient and User-Friendly Benchmark for Mobile LLM Agents

- Source: [paper](https://arxiv.org/html/2406.08184v1)
- Version read: arXiv:2406.08184v1
- Category: live Android · judgment from the view hierarchy and accessibility events
- Compiled: 2026-12-06

## Summary

It automatically evaluates mobile agents on 100 tasks across 10 SimpleMobileTools apps. Final view-hierarchy state is combined with accessibility events, and the benchmark is designed so that an existing agent can be connected with a small code change.

## Motivation

Several solution paths for the same task, and transient notifications such as a save confirmation, make it hard to judge completion accurately from action order alone or from the last UI alone.

## Problem

The goal is judged in real time without interfering with the agent's execution, and the benchmark collects success, unnecessary steps, termination errors, time, and token cost.

## Challenges

Pressing the save button can leave the agent on the same page. Moving to another page in order to confirm changes the agent's state, and UIAutomator cannot obtain a view hierarchy during a persistent animation. Agents also fail to align completion of the task with termination.

## Solutions

A per-task Python judgment function checks view-hierarchy conditions, and an Android AccessibilityService listener delivers events such as button clicks and window changes over a socket. State and event order are checked together, so other paths are allowed. Real devices and emulators are supported, and task difficulty is divided by the minimum number of actions.

## Evaluation

Against Sections 3–5, AppAgent, MobileAgent, AutoDroid, AndroidArena, and CogAgent are compared. The main environment is a Pixel 3a running Android 14, but AutoDroid uses Android 9 because of its dependencies. AppAgent's prior exploration is turned on, and CogAgent is run at 4-bit with no history, so a comparison of frameworks must state these conditions. Step efficiency is computed only on successful tasks, and the maximum number of steps is twice the minimum. In the paper, FN and FP mean early and late termination respectively, so they should not be confused with the usual classifier names.

Project connection: this is direct prior work that uses accessibility events to judge execution. Event-based verification itself cannot be claimed as a new contribution.
