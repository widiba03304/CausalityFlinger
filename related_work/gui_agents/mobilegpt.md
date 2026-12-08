# MobileGPT: Augmenting LLM with Human-like App Memory for Mobile Task Automation

- Source: [full paper](https://arxiv.org/html/2312.03003v3)
- Version read: arXiv:2312.03003v3
- Category: VH hierarchy·subtask memory·replay
- Compiled: 2026-12-06

## Summary

It carries out app tasks with Explore–Select–Derive, and remembers screens, subtasks, and actions in a hierarchy. It distinguishes cold-start, which infers a new instruction, from warm-start, which adapts a previous task and replays it.

## Motivation

Mobile tasks repeat, but having the language model replan every step on every run is slow and unstable. The aim is to reuse execution experience in the way a person remembers how to use an app and remembers its subtasks.

## Problem

A task learned once must be reused even when the arguments and the screen content change, and several tasks must be able to share common subprocedures.

## Challenges

A screen that implements the same function but looks different must be distinguished from a screen that looks similar but implements a different function. A stored node index is fragile when the content changes, and storing a wrong experience makes the error repeat.

## Solutions

The input is Android layout text that keeps the hierarchical information. App memory is built from per-function screen nodes and from edges that are parameterized subtasks. A page is identified by key UI attributes, and when attribute matching fails the language model's in-context adaptation is used. Required arguments are filled by slot filling, and the user can repair an execution. For this project, the paper proposes an experimental axis, beyond the current view hierarchy, of per-function memory and of information about past successes and failures.

## Evaluation

§4–7 were reviewed. The in-house data cover 8 apps and 80 tasks, with two instructions per task that change the arguments, for 160 instructions in total. The comparison that drops duplicate and discarded items across the three datasets covers 18 apps and 185 tasks, and that comparison does not use human-in-the-loop repair. The warm-start figure of 98.75% in a separate ablation is the condition in which paths that a person repaired after cold-start failures have been stored. That value must not be read as the success rate of a fully autonomous first run. A usability study with 23 participants is also included. The cost and latency comparison is restricted to the 77 tasks on which every method succeeded, and prior exploration is also required.
