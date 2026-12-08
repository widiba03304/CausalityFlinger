# Mobile-Bench — An Evaluation Benchmark for LLM-based Mobile Agents

- Source: [paper](https://aclanthology.org/2024.acl-long.478.pdf)
- Version read: ACL 2024, pp. 8813–8831
- Category: live Android · combined UI and API · CheckPoint
- Compiled: 2026-12-06

## Summary

It provides 29 apps and 103 APIs, and divides 832 queries into single-app single-task (SAST), single-app multi-task (SAMT), and multi-app multi-task (MAMT).

## Motivation

Operating through the UI alone increases the number of steps, and users request composite goals without naming an app. An environment is needed that evaluates the efficiency of APIs together with planning, app selection, and sequential execution.

## Problem

Starting from the home screen, the agent chooses an appropriate app and API or UI actions and carries out the goal, and the evaluation checks whether the key points of the process were passed.

## Challenges

Choosing the wrong API leads to a large branch, and a long action history makes progress hard to judge. Which checkpoints were passed is not the same thing as the quality of the final artifact.

## Solutions

Real voice-assistant queries, and queries expanded by GPT-4, are reviewed. Appium XML is converted to concise HTML, and a description of each app's APIs is provided. Order, AND, and OR conditions are applied to checkpoints over package, key phrase, and API. The baseline forms a full plan, then executes an API or UI action and looks back at the state before and after.

## Evaluation

Against Sections 3–4 and Tables 4–6, SAST, SAMT, and MAMT contain **332, 300, and 200** queries, and the step budgets are 10, 20, and 50. GPT-4 pass rates are **80.96%, 63.0%, and 26.5%**; removing the APIs yields 74.39%, 48.0%, and 9.5%. Pass judgment uses GPT-4, and checkpoint coverage is a separate metric. Because one API call counts as one step, this is not a comparison at the same execution authority as a GUI-only agent. The paper also states explicitly that checkpoints do not directly verify the quality of the final result.

Project connection: an experiment that only adds information to the agent must be distinguished from an experiment that gives the agent a stronger execution API.
