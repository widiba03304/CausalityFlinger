# CogAgent: A Visual Language Model for GUI Agents

- Source: [full paper](https://arxiv.org/html/2312.08914v3)
- Version read: arXiv:2312.08914v3
- Category: high-resolution visual understanding·GUI action model
- Compiled: 2026-12-06

## Summary

An 18B vision-language model that reads small text and UI elements and predicts actions directly from a screenshot. It covers general visual question answering and GUI navigation together, and the later CogAgent-9B product must be distinguished from the 18B model in the original paper.

## Motivation

Low-resolution vision-language models built for ordinary images do not preserve the dense text and small icons of a GUI. The aim is to build a model that can read the screen without HTML or a view hierarchy.

## Problem

Coordinate grounding and text recognition must be strengthened while the compute and memory cost is kept down as the full image is processed at high resolution.

## Challenges

Simply increasing the number of visual tokens makes the decoder's self-attention cost rise sharply. General visual understanding and GUI-specific ability must be kept at the same time, and per-platform actions must also be learned.

## Solutions

A 1120×1120 high-resolution encoder and a cross-attention path are added to the low-resolution path based on CogVLM. Fine detail is injected through a small high-resolution feature dimension. The model is pretrained on synthetic characters, OCR, documents, grounding, and web UI data, and action prediction is trained on GUI trajectories. For this project, the result shows that visual-resolution loss itself needs to be controlled before internal stack information is added.

## Evaluation

§2–4 were reviewed. It evaluates step success rate on Mind2Web and next-action matching on AITW. On AITW, the subsets are trained jointly, while the large GoogleApps subset is downsampled. It reports an overall gain of +2.61 pp relative to Auto-UI. This result is not an online success rate for completing new multi-step tasks on a real device. The architecture and data ablations check whether the high-resolution path yields a gain at a small number of FLOPs. Their own re-examination of errors also notes that, because several actions can be valid, agreement with the labeled answer can exclude actions that are actually possible.
