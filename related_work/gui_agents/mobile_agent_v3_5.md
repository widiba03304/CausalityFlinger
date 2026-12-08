# Mobile-Agent-v3.5: Multi-platform Fundamental GUI Agents

- Source: [full paper](https://arxiv.org/html/2602.16855v1)
- Version read: arXiv:2602.16855v1
- Category: GUI-Owl-1.5·tool/memory·multi-platform RL
- Compiled: 2026-12-06

## Summary

It proposes GUI-Owl-1.5, based on Qwen3-VL, and handles GUI and tools across several model sizes and instruct and thinking forms. It combines a web-rendered virtual environment, a unified chain of thought, and multi-platform RL.

## Motivation

The aim is to supplement interaction data that are hard to obtain in real apps because of CAPTCHA and unstable feedback, and to expand the memory and tool-use ability needed for long-horizon tasks.

## Problem

Data from real environments and from virtual environments must be trained into one policy, and optimization for one platform must be kept from interfering with optimization for the others.

## Challenges

GUI knowledge, the expected effect of an action, reflection, and progress state are separate. If a grouped rollout is entirely success or entirely failure, the training signal disappears, and error prefixes that arise during data collection must also be handled.

## Solutions

DAG-based instructions and checkpoints preserve successful prefixes, and atomic actions, document editing, and similar behaviors are generated at scale in the virtual environment. Knowledge from documents and forums is converted into QA, and action-conditioned descriptions of the next screen are used as world-model supervision. It uses a chain of thought that unifies observation, memory, reflection, and progress, together with a context of a recent window plus past conclusions. MRPO includes an on-policy rollout buffer and per-platform training strategies.

## Evaluation

§2–3 were reviewed. It reports 8B-Thinking AndroidWorld 71.6% and 32B-Instruct MobileWorld 46.8%. ScreenSpot-Pro 72.9% and 80.3% with crop refinement are different conditions. Removing the chain of thought drops AndroidWorld from 71.6% to 65.0%. The Mobile-Eval drop from 86.7% to 50.0% when the virtual environment is removed is the authors' own Chinese-app evaluation, and must be distinguished from the identically named benchmark of the original Mobile-Agent. The abstract mentions models up to 235B, but the detailed evaluation is mainly six variants at 2B, 4B, 8B, and 32B. All of the peak scores must not be bundled as the performance of a single model.
