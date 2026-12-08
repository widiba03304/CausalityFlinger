# Android in the Wild — A Large-Scale Dataset for Android Device Control

- Source: [paper](https://arxiv.org/html/2307.10088v2)
- Version read: arXiv:2307.10088v2
- Category: static Android demonstrations · BC/LLM baselines
- Compiled: 2026-12-06

## Summary

Large-scale Android demonstration data that links a natural-language goal with screens and actions. It includes 715,142 episodes, 30,378 unique instructions, and 5,689,993 screens, and it covers Android 10 through 13 and 8 devices.

## Motivation

Existing datasets are small, or they assume that UI metadata and element IDs exist. Training material is needed that, as in real use, reads meaning from pixels, produces a precise gesture, and can generalize to a new app, a new OS, and a new instruction.

## Problem

The next action is predicted from the user goal and the current screen, and the evaluation measures whether the policy holds under a shift in the distribution of language, apps, and OS. The relationship between matching the action label and actually completing the task is examined as well.

## Challenges

On surfaces such as canvas and WebView, structural information is insufficient, and OCR and icon detection are incomplete. Several correct paths for the same goal, repeated instructions, gesture precision, and accumulation of errors in later steps make evaluation difficult.

## Solutions

A person's operation of the emulator is recorded, and touch and lift are compressed into a dual-point gesture given by start and end coordinates. OCR and information about 96 icon types are provided for convenience, and the tree is not treated as a required input. The data are organized into four multi-step subsets, a Single subset produced by hindsight relabeling, and splits for the standard setting, a new OS, a new subject or verb, and a new domain. Transformer BC with and without history is compared with PaLM 2 prompting.

## Evaluation

Against Sections 3–5 and Tables 2–4, BC-history reports partial action match of **73.1** on the standard split, 63.2 on new Android, and 59.7 on a new domain. BC-single on the standard split is 68.7. Equivalence is judged by distance or an expanded bounding box for taps, and by the principal axis for scrolls, and a complete match requires every step to be correct. A GoogleApps sample was also judged by people, confirming that complete match falls below actual success because of alternative paths. The default split is episode-wise, so it is kept distinct from the instruction-wise split used in later papers.

Project connection: the effects of information derived from pixels, and of history, can be seen here, but live evaluation of input delivery, rendering, and recovery from failure requires a separate environment.
