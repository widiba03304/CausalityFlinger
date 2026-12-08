# Mobile-Agent-E: Self-Evolving Mobile Assistant for Complex Tasks

- Source: [full paper](https://arxiv.org/html/2501.11733v2)
- Version read: arXiv:2501.11733v2
- Category: hierarchical roles·experience memory·execution shortcuts
- Compiled: 2026-12-06

## Summary

It separates Manager, Perceptor, Operator, Action Reflector, and Notetaker, and when a task ends it extracts Tips and executable Shortcuts from the experience and reuses them on the next task.

## Motivation

The authors argue that early mobile evaluation, centered on short instructions, does not adequately measure long-horizon execution of real information gathering, recommendation, and travel planning, or the ability to learn from experience.

## Problem

The goals, observed facts, and failures of a long task must be retained, and repeated subprocedures must be reused while still being applied safely when the screen has changed.

## Challenges

The information needed for high-level planning differs from the information needed to choose coordinates. Repeated failures call for a revision of the plan, but replanning the whole task on every single failure raises the cost. The experience worth remembering must also be selected.

## Solutions

The visual Perceptor provides OCR, icon detection, and descriptions, and does not use XML. The Manager plans from the screenshot, the progress, and the notes, and the Operator receives fine-grained perception, recent actions, and errors. Repeated errors are escalated to a higher role. Shortcuts are bundles of atomic actions that carry preconditions and arguments, and Tips are lessons in natural language. The external memory of a frozen model is updated, with no update to the weights.

## Evaluation

§2–4 were reviewed. Mobile-Eval-E consists of 25 hand-written instructions across 5 scenarios, and 76% of them are multi-app. The Satisfaction Score from a human rubric is the main metric, and it differs from a full-success rate. The 22.1% improvement over prior methods under the GPT-4o condition, and the 33.9% improvement once evolution is included, are relative comparisons on that metric. The five instructions in each scenario share memory, and when experience is extracted, future instructions that have not yet been executed are also provided. This must be distinguished from a lifelong setting that does not know future tasks. Termination on repetition and on error, and the cap of 40 iterations, also determine performance.
