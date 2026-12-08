# Mobile-Bench-v2 — A More Realistic and Comprehensive Benchmark for VLM-based Mobile Agents

- Source: [paper](https://arxiv.org/html/2505.11891v3)
- Version read: arXiv:2505.11891v3
- Category: offline-graph multiple paths · noise · clarification
- Compiled: 2026-12-06

## Summary

On a mobile UI corpus stored as a graph, multiple paths are allowed, and advertisements, pop-ups, and ambiguous instructions are evaluated as separate splits. The benchmark tries to narrow the gap between simply matching the action label and the branching and recovery of real use.

## Motivation

In a live environment, reward and state are unstable, and a static single path penalizes a correct alternative. Screens that are too clean, and instructions that are complete, do not reflect real user situations.

## Problem

Inside the recorded graph, the evaluation asks whether the agent finds a path that achieves the goal and the key slots, and whether it handles noise, recovers from a wrong branch, and asks the user when a question is needed.

## Challenges

The benchmark must manage context-dependent functions of similar buttons, incorrectly generated instructions, the moment an advertisement is dismissed together with observation delay, and the range of information that can be obtained by asking.

## Solutions

GIAS generates instructions in the order GUI description, action intent, slots between screens, and template filling. Common contains 12,854 instructions and 800 templates across 49 apps; the noisy and ambiguous splits contain 100 instructions each. A split of real noisy apps is kept distinct from a split that inserts advertisements into AITZ. Question-and-answer pairs for missing slots are provided, while questions that directly ask for the action answer or for an element's function are restricted.

## Evaluation

Against Sections 3–4 and Tables 3–7, zero-shot evaluation on Common uses **Random-800** because of cost. Full action match on a single path is distinguished from success rate defined as reaching the final page on a multi-path graph. High TYPE accuracy can still leave grounding errors, and on a multi-path graph a model's mistaken judgment changes later states. Gains from training on noisy data, and from clarification, differ by model and by split. The figure 12,854 in this version must not be mixed with the 12,856 that appears in other notations. An offline graph does not contain every branch of a real Android runtime.

Project connection: the case of pressing a different element after a pop-up has disappeared, because of observation delay, connects directly to research on the timing of input and observation.
