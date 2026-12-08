# Mobile-Agent-v2: Mobile Device Operation Assistant with Effective Navigation via Multi-Agent Collaboration

- Source: [full paper](https://arxiv.org/html/2406.01014v1)
- Version read: arXiv:2406.01014v1
- Category: planning·decision·reflection separation·short-term memory
- Compiled: 2026-12-06

## Summary

It separates planning, action decision, and reflection after an action, and adds a memory that stores important content from past screens. The framework is meant to reduce information dropped from a long history and incorrect execution.

## Motivation

When a single model has to interpret the screen, track task progress, and recover from errors all at once, it forgets requirements or repeats mistakes on complex tasks.

## Problem

Completed subgoals and information read in other apps, as well as the current screen, must be connected to the decision, and the actual effect of an action must be checked.

## Challenges

Putting the long raw history into the context increases cost and scatters attention. Differences between the screen before and after an action are hard to judge accurately, and app usage that the model does not know also remains.

## Solutions

OCR, icon detection, and icon-description modules supply elements and coordinates. The planning agent summarizes the state of progress, and the decision agent executes with reference to the memory and the reflection. The reflection agent compares the screenshots from before and after the action. In a separate knowledge-injection condition, a person adds operational hints. That is a different kind of information from observation of the system's internal state.

## Evaluation

§3–4 were reviewed. Combining English on Android with non-English on HarmonyOS, 88 instructions are actually executed. The Table 4 ablation reports a basic success rate of 88.6% and an advanced success rate of 61.4% for the full configuration, and compares by removing roles and memory. Knowledge injection gives hints only on instructions that originally failed, so it differs from a general-knowledge condition that is fixed independently. In the single-step transformation evaluation, SR = decision accuracy must be distinguished from the original multi-step task SR. The gain from separating roles includes an increase in the number of calls.
