# Mobile-Agent-v3: Fundamental Agents for GUI Automation

- Source: [full paper](https://arxiv.org/html/2508.15144v2)
- Version read: arXiv:2508.15144v2
- Category: GUI-Owl-based model·experience generation·collaborative framework
- Compiled: 2026-12-06

## Summary

It jointly proposes a native GUI model called GUI-Owl and the Mobile-Agent-v3 framework that uses that model in several roles. The model's own performance and the performance of the role-based system must be read separately.

## Motivation

Existing models are either specialized to per-platform visual actions or depend on prompts over a general-purpose API. The aim is to build a foundation model that jointly learns grounding, planning, transition understanding, and carrying out collaborative instructions.

## Problem

Visual execution data must be scaled, the quality of reasoning must be verified, and the policy must be improved under the sparse reward of long trajectories.

## Challenges

It is hard to check whether a thought produced by an LLM actually leads to an action. Online rollouts are expensive and fail often, and a long context increases inference cost and omitted information.

## Solutions

Self-evolving trajectory generation, correctness filtering, and per-task guidance are applied to Qwen2.5-VL-based 7B and 32B models. They train on material that explains action effects from before-and-after screens, and on planning knowledge, and after reasoning they predict the actual action again in order to select. Static GRPO and trajectory-aware relative policy optimization are used. The framework connects RAG, Manager, Worker, Reflector, and Notetaker, and keeps the most recent one to three screens plus a summary.

## Evaluation

§2–5 and §7 were reviewed. GUI-Owl-7B reports AndroidWorld 66.4% and OSWorld-Verified 29.4%. Table 8 of the framework evaluation reports GUI-Owl-32B at 62.1% on AndroidWorld under the condition of placing the model inside Mobile-Agent-E, so that figure must not be added directly to the native score. The OSWorld framework evaluation covers only a subset. The trajectory RL ablation is also run on OSWorld, so it is not direct evidence of the same effect on mobile. In this project, image history, transition descriptions, RAG, and memory can be treated as separate information axes.
