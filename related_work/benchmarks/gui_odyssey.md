# GUIOdyssey — A Comprehensive Dataset for Cross-App GUI Navigation on Mobile Devices

- Source: [paper](https://openaccess.thecvf.com/content/ICCV2025/papers/Lu_GUIOdyssey_A_Comprehensive_Dataset_for_Cross-App_GUI_Navigation_on_Mobile_ICCV_2025_paper.pdf)
- Version read: ICCV 2025 camera-ready
- Category: static cross-app demonstrations · history modeling
- Compiled: 2026-12-06

## Summary

A cross-app dataset of 8,334 episodes, 212 apps, 1,357 app combinations, and 6 devices, with an average length of 15.3 steps. It also proposes OdysseyAgent, which uses semantic annotation and a history resampler.

## Motivation

Passing information between apps, and carrying out long tasks, is hard to learn well enough from single-app demonstrations alone. A method is needed that retains previous screens and actions while limiting inference cost.

## Problem

The next action is predicted from the current screen, the user goal, and past context, and the policy is expected to generalize to new tasks, devices, and apps. The dataset is used to separate which representation of history contributes to performance.

## Challenges

Long trajectories accumulate errors and greatly increase the number of screenshot tokens. Coordinate history alone makes the meaning of the past hard to recover, and forgetting content at an app switch causes the later work to collapse.

## Solutions

From 91 high-level templates, the app, the content, and the phrasing of the sentence are varied, and a person demonstrates the task. GPT-4o generates the low-level instruction, an understanding of the screen, past context, and the reason for the decision. A history resampler, which compresses past screenshot tokens with learnable queries and cross-attention, is attached to Qwen-VL. Ablations compare action, screenshot, and context alone and in combination.

## Evaluation

Against Sections 3–5 and Tables 2–4, OdysseyAgent trained on the semantic annotations reaches a Test-Random AMS of HL **78.24** and LL **88.15**. With no history, overall AMS/SR is 55.60/1.49; combining the three histories yields 66.84/6.32. Here SR is **offline episode match**, which requires every recorded action to be matched. Because the match uses tolerance criteria of coordinate distance, SAM2 regions, scroll direction, and text similarity, it differs from a live success rate. The 7,735 episodes of the early arXiv version are kept distinct from this conference version.

Project connection: this is among the most direct data studies for comparing whether a semantic summary of a trace is more useful than raw screen and action history.
