# AnyAppBench — Same Tasks, Different Apps: Why Mobile GUI Agents Fail to Generalize?

- Source: [paper](https://arxiv.org/html/2609.34139v1)
- Version read: arXiv:2609.34139v1
- Category: live Android · same goal / different apps · sub-goal intervention
- Compiled: 2026-12-06

## Summary

Generalization is measured by holding the goal and the semantic success conditions fixed and changing only the app. It provides 10 functional categories, 100 task templates, 52 apps, and 520 task–app pairs.

## Motivation

A high score on an existing app is hard to attribute either to understanding of the goal or to familiarity with that app's UI. Out-of-distribution evaluation that changes the task and the app together cannot separate the cause.

## Problem

The benchmark tests whether the same goal also succeeds on a new app of the same kind, and whether adding app-independent sub-goals narrows the gap.

## Challenges

Even for the same goal, terminology, structure, permissions, and how data are stored differ. A VLM judge that classifies failures as planning or grounding is itself error-prone, so verification of success and judgment of cause must be separated.

## Solutions

The 11 original AndroidWorld apps and 41 new apps are held fixed, and each task–app pair is given an app-specific verifier that checks the same goal. A shared executor with six primitives provides a screenshot and filtered accessibility. C1 supplies the instruction only. C2 adds the same sub-goals from an external generator that does not see the screen or the answer. The failure judge is compared with a separate judge and with human annotation.

## Evaluation

Thirteen baselines are covered against Sections 3–4. The equal-app average of the 11 instruction-only agents is reported as **38.7%** on the original apps and **27.3%** on the new apps. The C2 effect differs in direction by category group, at +3.2 pp and −3.5 pp, and does not close the gap. The scopes of all of C1, of local models on C2, and of the human audit differ, so their denominators are not combined. Improvement from sub-goals does not itself supply information about where to press on the new UI.

Project connection: whether app memory and OS-level information transfer to a new app can be tested under controlled conditions. A causal effect of a particular kind of information is not established from cause-judge labels alone.
