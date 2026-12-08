# UI-TARS: Pioneering Automated GUI Interaction with Native Agents

- Source: [full paper](https://arxiv.org/html/2501.12326v1)
- Version read: arXiv:2501.12326v1
- Category: native screenshot model·thought/action·reflection training
- Compiled: 2026-12-06

## Summary

An end-to-end GUI model that looks at a screenshot and directly generates a thought and an action. It integrates perception, grounding, a unified action space, reasoning, and online experience learning into one policy.

## Motivation

Systems that wrap a commercial API in complex prompts and roles are large in structure and cost, and the model itself is hard to improve. The aim is to train GUI-use ability into the weights.

## Problem

The path from precise perception through long-horizon planning and error recovery must be connected, and high-quality interaction data, which are not yet sufficient, must be expanded continuously.

## Challenges

Small UI elements, per-platform actions, failure recovery that success demonstrations alone do not cover, and the bias of reasoning generated after the fact so that it looks plausible once the correct action is known, are the problems.

## Solutions

About 50B tokens are used for Qwen2-VL-based 2B, 7B, and 72B models. Perception, grounding, and trace data are brought together, and the most recent five screens plus past thoughts and actions are used. It uses bootstrapping that does not reveal the correct action in advance, generates several thought–action pairs, and keeps the ones that are correct; VM rollouts; filtering by rules, a VLM, and humans; and reflection tuning and DPO on error–correction pairs.

## Evaluation

§4–5 were reviewed. The original paper's AndroidWorld SR is 46.6%, and OSWorld is 24.6% at 50 steps and 22.7% at 15 steps. These figures are kept distinct from later models such as UI-TARS-1.5. Offline step evaluation on AndroidControl and GUI-Odyssey is separated from actual online task SR. The SFT and DPO checkpoints for OSWorld are also not the same as the SFT checkpoints used for the other benchmarks. The effect of making thoughts longer is not always a gain on a single sample or in-domain, and the selection cost of a best-of-N comparison must be taken into account.
