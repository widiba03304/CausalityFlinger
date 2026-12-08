# MobileGym++ Bench (OpenMobile-2)

- Source: [paper](https://arxiv.org/html/2610.14157v1)
- Version read: arXiv:2610.14157v1, 2026-10-09
- Category: commercial-app simulation and GUI/API contrastive evaluation
- Compiled: 2026-12-06

## Summary

The MobileGym++ environment and evaluation set proposed in the OpenMobile-2 paper. It newly adds 35 simulated commercial apps to MobileGym, for 63 clients in total, and evaluates 215 long-horizon tasks under GUI-only and GUI-plus-app-tool conditions, with the same state and the same judge.

## Motivation

Public mobile environments are skewed toward simple system apps, while real commercial apps impose large constraints around initialization, accounts, and servers. The aim is to increase the depth of commercial tasks while controlling the comparison between the GUI and structured interfaces.

## Problem

Several apps that hold persistent state, such as orders, budgets, and schedules, must be composed, and the evaluation must check whether a value found across apps was written onto the correct business object.

## Challenges

A shallow replica that only resembles the screen makes real task ability hard to measure. Once app tools are added, it is also hard to tell whether the task became easier because information increased or because the action sequence was shortened.

## Solutions

A state schema and an interaction graph are designed first, then corrected by human comparison against the real app and by replaying transitions. Clipboard, share, payment, and media handoff are implemented. More than 300 app-native tools are exposed across more than 50 apps, and they read and write the same state as the GUI. The evaluator uses the business-state diff before and after execution. The setup is highly relevant as an experimental basis on which adding system information can be separated from adding action APIs.

## Evaluation

Sections 3–5 were reviewed. Of the 215 tasks, 109 are single-app, 74 are two-app, 27 are three-app, and 5 are four-app. The 27B hybrid SFT moves hybrid evaluation from 57.7% to 65.6%; learned tool use is reported as +10.3 pp over the GUI and an average reduction of 5.8 steps. The effect of merely providing the tools is small or unstable. More than 110 apps is the scale of the training playground once the Android emulator is included, and must be distinguished from the 35 new simulator apps or from the number of evaluation apps. The environment cannot be used directly to measure a real Android stack.
