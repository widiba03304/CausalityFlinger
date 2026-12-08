# AndroidArena — Understanding the Weakness of Large Language Model Agents within a Complex Android Environment

- Source: [paper](https://arxiv.org/html/2402.06596v1)
- Version read: arXiv:2402.06596v1
- Category: live Android · cross-app cooperation and constraints · failure analysis by capability
- Compiled: 2026-12-06

## Summary

It builds an Android control environment and a task generator, and analyzes the understanding, reasoning, exploration, and reflection of LLM agents. It covers cooperation across several apps and user constraints, as well as single-app tasks.

## Motivation

An overall success rate alone does not show which capability is lacking in a dynamic action space, in planning across apps, and in compliance with prohibited actions and preferences.

## Problem

It evaluates multi-step actions and answers that are not unique, and it separates repeated errors from the actual effect of reflection.

## Challenges

Interpreting large XML and small status indicators, dynamic UI, compliance with task conditions, and repetition of a wrong action are difficult. Performance also rises from the extra retry opportunity given along with reflection, which confounds interpretation of the cause.

## Solutions

UIAutomator XML is compressed by removing unimportant tags and merging nodes, and element IDs are assigned. App functions are searched for and summarized from the web, and tasks are then created with Evol-Instruct and human verification. Reference actions and the execution are aligned with LCS, and a GPT-4 trajectory judge is used together with that alignment. An exploration cue that places visited states and counts of chosen actions into the prompt is tested.

## Evaluation

Against Sections 5–7, single-app and constrained tasks have a maximum of 15 steps, and cross-app tasks have 30. GPT-4's single-app success rate is reported as **75.9%**, a figure that differs from success over the whole environment or on other benchmarks. The correlation coefficients between the GPT-4 judge and the other completion metrics are 0.87 and 0.91, but correlation does not mean exact agreement with humans. Comparing Reflexion with simple re-execution showed no clear additional gain, and a count-prompt experiment on the Camera app reports a 27% improvement. That improvement is not used as a uniform gain across the whole benchmark.

Project connection: this is direct evidence for matching the retry budget and the amount of information, and for separating causes of failure, when judging whether an extra trace is useful.
