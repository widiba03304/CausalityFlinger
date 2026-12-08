# Ferret-UI 2: Mastering Universal User Interface Understanding Across Platforms

- Source: [full paper](https://arxiv.org/html/2410.18967v2)
- Version read: arXiv:2410.18967v2
- Category: multi-platform UI understanding·high-quality structural annotation
- Compiled: 2026-12-06

## Summary

Extends Ferret-UI to iPhone, Android, iPad, Web, and AppleTV. More accurate element annotation and adaptive high-resolution partitioning are the core.

## Motivation

Detector-based label errors in the first model, and its mobile-centric scope, limit cross-platform generalization. The aim is to improve understanding of diverse screen types.

## Problem

Different label schemes, aspect ratios and sizes, and per-platform data scales must be unified. The goal is for the same model to support both referring, which describes an input region, and grounding, which finds the location of a specified element.

## Challenges

Data scarcity on smaller platforms, OCR errors, ambiguity of overlapping regions, and the resolution and token cost of image partitioning are the problems.

## Solutions

Boxes are obtained from human annotation and from DOM/RICO structure and mapped onto 13 widget classes. Elementary and advanced tasks are created, and color and corner SoM for GPT-4o raises generation quality. CLIP global and local features, adaptive N-gridding, and a region sampler are used. Vicuna-13B, Llama3-8B, and Gemma-2B are compared.

## Evaluation

§3–4 were reviewed. It evaluates 45 benchmark configurations from 5 platforms × 9 task types, plus GUIDE and GUI-World. Llama3-8B's advanced GPT-4o score of 89.73 and GUIDE IoU of 55.78 are answer and region agreement metrics. They must not be read as 89.73% autonomous task success. The advanced evaluation includes a judge from the model family used for generation. Screens whose non-ASCII characters exceed 5% are removed, so the evidence for multilingual app generalization is also limited.
