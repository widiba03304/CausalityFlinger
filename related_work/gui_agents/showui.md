# ShowUI: One Vision-Language-Action Model for GUI Visual Agent

- Source: [full paper](https://arxiv.org/html/2411.17465v1)
- Version read: arXiv:2411.17465v1
- Category: lightweight VLA·visual-token reduction·visual history
- Compiled: 2026-12-06

## Summary

A GUI vision-language-action model based on Qwen2-VL-2B. Visual-token selection and interleaved screenshot–action training improve grounding and navigation for a small model.

## Motivation

A GUI needs high resolution, but it contains a great deal of background and empty space, so treating every patch equally, as with an ordinary image, is inefficient. The aim is to achieve useful visual control with a small model.

## Problem

Redundant tokens must be reduced while positional relations are preserved, and per-platform actions and screen history must fit into one training format.

## Challenges

Averaging tokens that share the same background damages positional information. A large volume of static text can also dominate training over the more important icon and function data.

## Solutions

It builds a UI connected graph of RGB-similar patches and selects some of the tokens inside a component together with their original position embeddings. It distinguishes the action–query format used for grounding from the action–visual streaming format used for navigation. Platform differences are described with JSON actions and an action README. It uses a curated set on the order of 256K examples and trains on past screens as well.

## Evaluation

§2–3 were reviewed. It reports about 75.1% grounding on ScreenSpot, and about a 33% reduction in tokens together with about a 1.4× speedup. AITW and Mind2Web are mainly offline action evaluations, and online MiniWoB zero-shot is 27.1%. These figures are not Android real-device task SR. The comparison with and without visual history shows cases in which the current screen alone is not enough. The paper itself also points out that offline training alone does not adequately resolve online recovery and out-of-distribution errors.
