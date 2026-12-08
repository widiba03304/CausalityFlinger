# OS-Atlas: A Foundation Action Model for Generalist GUI Agents

- Source: [full paper](https://arxiv.org/html/2410.23218v1)
- Version read: arXiv:2410.23218v1
- Category: multi-platform grounding·unified action space
- Compiled: 2026-12-06

## Summary

OS-Atlas-Base is trained on grounding data from five platforms, and the action model OS-Atlas is built from action data. It proposes both a mode that is attached as a grounder and a mode that acts directly.

## Motivation

Training skewed toward web data, and action names that conflict from one platform to another, hinder generalization of a general-purpose GUI policy. The aim is to increase real structural data for desktop and mobile.

## Problem

A large, high-quality UI grounding corpus must be collected, and actions from different datasets must be converted into a common representation that can be trained jointly.

## Challenges

Desktop accessibility APIs differ by operating system, and the existing ScreenSpot also contains annotation errors. Removing every platform-specific action limits what the model can do, and mixing those actions unchanged confuses the model.

## Solutions

More than 2.3M screenshots and 13M elements are collected from HTML, each OS's a11y API, and automatic exploration. GPT-4o generates low-level instructions from before-and-after screens. Common click, type, and scroll actions are combined with user-defined custom actions. A 4B InternVL and a 7B Qwen2-VL are used. ScreenSpot-V2, which corrects about 11.32% of the errors in ScreenSpot, is also released.

## Evaluation

§3–5 were reviewed. Standard accuracy of the 7B Base on the original ScreenSpot is 82.47%, and the condition that uses a GPT-4o planner is 85.14%. Results on V2 and on the original ScreenSpot are separate. Action evaluation mainly measures step type, grounding, and SR on a given screenshot, on AndroidControl, GUI-Odyssey, and similar benchmarks. SR here is not episode task completion. Even an out-of-distribution action evaluation can include part of that corpus in grounding pretraining, so it must not be read as the data having been unseen in every sense. The web-only versus cross-platform ablation shows the importance of diversity in the training information.
