# Agent S2: A Compositional Generalist-Specialist Framework for Computer Use

- Source: [full paper](https://arxiv.org/html/2504.00906v1)
- Version read: arXiv:2504.00906v1
- Category: generalist computer use·hierarchical planning·grounding specialists
- Compiled: 2026-12-06

## Summary

A Manager and a Worker take charge of planning at the semantic level, and visual, textual, and structural grounding specialists find the actual target. A system centered on the desktop is also applied to AndroidWorld.

## Motivation

The authors argue that combining a general model's planning ability with a specialist model's accurate localization can reduce the bottleneck that appears when one model has to handle everything.

## Problem

During a long task, the plan must be updated to match new observations, and a natural-language action must be connected to the actual control suited to that domain.

## Challenges

A pixel click, selection of a character boundary, and a spreadsheet update each require a different kind of grounding. Fixing the initial plan leaves the system unable to respond to information obtained later.

## Solutions

The Worker chooses among the UI-TARS visual grounder, the Tesseract OCR textual grounder, and the UNO structural interface. The Manager updates the remaining plan each time a subgoal is completed. Past interaction knowledge from Agent S, and contextual web knowledge, are also used. Even when observation is screenshot-based, a structured spreadsheet update is an additional action interface and must be distinguished from simple pixel-only control.

## Evaluation

§3–4 were reviewed. Evaluation covers 369 OSWorld tasks, 154 WindowsAgentArena tasks, and 116 AndroidWorld tasks. The reported AndroidWorld success rate is 54.3%. The 15-step and 50-step comparison on the desktop, and the ablation on a 65-task OSWorld subset, are the core analyses, and that effect must not be interpreted as having been verified directly on mobile. Both the backbone and the grounding model affect performance. For this project, the comparison design that fixes the planner and swaps the grounder and the structural and textual observations can be used as a reference.
