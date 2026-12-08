# Do Multi-Agents Dream of Electric Screens? Achieving 100% on AndroidWorld Through Task Decomposition

- Source: [full paper](https://arxiv.org/html/2602.07787v2)
- Version read: arXiv:2602.07787v2
- Category: screenshot+VH·structural execution·verification·recovery
- Compiled: 2026-12-06

## Summary

A mobile automation system that combines several LLM roles with deterministic execution nodes and adds input read-back, goal verification, and loop detection. The November 2026 revision separates the initial structural analysis from the evaluation of the final reliability improvements.

## Motivation

Even when the model intends the correct action, the whole task falls apart if focus, keyboard, input, or termination verification fails. The aim is to raise the stability of repeated runs above the best single-run score.

## Problem

Planning, device-state interpretation, and execution must be separated, failures must be blocked from propagating into later actions, and completion must be confirmed with actual device evidence.

## Challenges

The model's claim of completion can differ from the actual state, and loops arise that repeat the same strategy. Differences in support across environments, and rules fitted to development tasks, also make evaluation generalization difficult.

## Solutions

It uses five LLM roles—Planner, Orchestrator, Contextor, Cortex, and Executor—together with deterministic execution, context cutting, and join nodes. It passes the screenshot, the UI tree, app and date information, and tool results. After input, it reads the actual string and compares outcomes such as MATCH/MISMATCH, and an execution bundle stops at the first failure. A state–action repetition detector and an evidence-based goal verifier induce replanning. read_full_list, inspect_rows, and calculate are information and computation privileges beyond the screenshot.

## Evaluation

§4–7 were reviewed. On the final frozen commit, AndroidWorld's 116 tasks with held-out seeds 71–73 give pass@3 = 100%, mean success of 98.0%, and pass^3 = 94.0%, where pass^3 is success on all three runs. The 100% must not be read as pass@1. Of these, 92 tasks have a new instance, and the remainder are not all rewritten as new task content. Tasks are split and run as 87 cloud, 16 phone, and 13 stock emulator, and the final internal budget is 1,500 graph steps / 3,600 seconds. The initial ablation was not rerun on the final version. Development repeatedly used other seeds of the same task template, and some rules specific to goal wording have been made public. Information privileges, budget, and seed generalization must be compared separately.
