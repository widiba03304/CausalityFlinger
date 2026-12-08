# MobileUse: A GUI Agent with Hierarchical Reflection for Autonomous Mobile Operation

- Source: [full paper](https://arxiv.org/html/2507.16853v1)
- Version read: arXiv:2507.16853v1
- Category: visual agent·multi-timescale reflection·prior exploration
- Compiled: 2026-12-06

## Summary

After prior app exploration, it executes mobile tasks by coordinating an Operator, a Progressor, and Reflectors at the action, trajectory, and overall-goal levels. MobileUse is a paper distinct from Minitap's mobile-use software.

## Motivation

Predicting only step-by-step actions accumulates wrong clicks, repeated loops, and missed long-term goals. The aim is to check errors over different time ranges and to invoke reflection only when it is needed.

## Problem

The immediate effect of an action, progress along the recent trajectory, and satisfaction of the final requirements must be verified separately and connected to the next decision.

## Challenges

VLM reflection can itself produce errors, and calling several models every time increases latency. The effect of prior-exploration knowledge must also be separated from the reflection framework itself.

## Solutions

The Action Reflector looks at the before-and-after screens and the difference region, and the Trajectory Reflector runs according to repeated actions, repeated screens, and accumulated errors. When termination is requested, the Global Reflector reviews the history and the most recent four screenshots. Reflection-on-demand and progress summaries are used, and app knowledge explored without an instruction is retrieved and passed in. This is a basis for experimenting with this project's before-and-after change and stall-detection information.

## Evaluation

§3–4 were reviewed. It reports AndroidWorld 62.9% and AndroidLab 44.2% SR with a Qwen2.5-VL-72B base. That is +27.9 pp over the same base model. In the ablation, hierarchical reflection is reported at +12.1 pp and additional prior exploration at +1.3 pp, separating the effects of the components. Reflection corrects 18 failures, but misjudgments also exist. The gain comes from allowing extra execution steps and model calls, so latency and call budget must be matched as well. The experiments are mainly two benchmarks on an emulator.
