# AndroidLab — Training and Systematic Benchmarking of Android Autonomous Agents

- Source: [paper](https://arxiv.org/html/2410.24024v2)
- Version read: arXiv:2410.24024v2
- Category: live Android · XML and SoM · instruction tuning
- Compiled: 2026-12-06

## Summary

A study of an environment, a benchmark, and training data that evaluates 138 tasks across 9 apps on a reproducible Android virtual device, and that compares XML-based language models with SoM-based multimodal models in a shared action space.

## Motivation

Existing results, which are skewed toward prompting closed models, make it hard to analyze systematically the effect of training open models and the difference between ways of observing the screen.

## Problem

Text-only and multimodal agents are evaluated while they are given the same UI elements and the same kinds of actions. Overall-goal achievement, sub-goal achievement, unnecessary actions, and improvement from training are measured together.

## Challenges

XML extraction can stall because of dynamic animation, and the observation representation is long. Looking only at the final screen misses a sub-goal that has already passed. Model performance is easy to confound with the effects of modality, prompting, and fine-tuning.

## Solutions

Compressed XML is built alongside a set-of-marks view that numbers the same elements. Essential page state is checked for 93 operation tasks and 45 query tasks, and query answers are compared with a language model. App history, time, and location are fixed, and offline apps are used. The annotation tool uses an AccessibilityService to control when extraction happens. Of the full Android Instruct set of 10.5K traces and 94.3K steps, models are trained on the 726 traces and 6,208 steps that belong to the benchmark apps.

## Evaluation

Against Sections 3–5 and Tables 1–3, a task starts inside the target app, with a maximum of **25 steps** and a wait of 3 seconds after each action. The best success rate is **31.16%**, for XML with GPT-4-1106-preview and for SoM with GPT-4o. After training, average SR rises from 4.59% to 21.50% for LLMs and from 1.93% to 13.28% for LMMs. RRR can exceed 100 when the path is shorter than a human's, and a screen change under ROR is not equivalent to progress toward the goal.

Project connection: a direct reference for matching the action space when information modalities are compared, and for controlling the time of observation.
