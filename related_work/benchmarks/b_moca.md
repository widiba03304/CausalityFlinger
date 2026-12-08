# B-MoCA — Benchmarking Mobile Device Control Agents across Diverse Configurations

- Source: [paper](https://arxiv.org/html/2404.16660v3)
- Version read: arXiv:2404.16660v3
- Category: live Android · device, UI, and language randomization
- Compiled: 2026-12-06

## Summary

It evaluates generalization of mobile control agents with 131 everyday tasks and a range of device configurations. This is the 2025 v3 version, which differs from the early version's 60 tasks.

## Motivation

A policy that performs well on one device, one language, and one icon layout can fail on the different configuration of a real user. Agents and training material that remain valid under changes to the environment are needed.

## Problem

It measures whether performance holds when UI layout, size, background, language, and device change while the task goal stays fixed.

## Challenges

Large text or a high DPI changes scrolling and screen structure, and if the target app is not on the home screen, exploration is required. Imitating a demonstration exactly can press a different element on a new device. Adding images also increases context length and noise.

## Solutions

A rule-based success detector inspects system information, app data, and view-hierarchy attributes. Forty-five configurations are split into 35 for training and 10 for test, and the comparison covers text and multimodal foundation agents, LoRA Llama-3, and BC based on a VLM encoder. BC's 385 discrete actions are 378 grid taps, 4 scrolls, and 3 navigation actions.

## Evaluation

Against Section 4, the zero-shot comparison on all 131 tasks is kept separate from the detailed comparison on 6 hard representative tasks. Adding more demonstrations and more visual input does not always improve results. Training BC on 35 environments instead of 7 raises success on the representative Language task from **23% to 53%**. That figure is not the average over all tasks. There is also an analysis that changes language, DPI, and icon layout one at a time.

Project connection: this is a good setting for checking whether trace memory only memorizes a particular UI configuration. It can also check whether extra system signals keep their benefit when layout and language change.
