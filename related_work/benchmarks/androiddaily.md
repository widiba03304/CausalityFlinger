# AndroidDaily — A Verifiable Benchmark for Mobile GUI Agents on Real-World Closed-Source Applications

- Source: [paper](https://arxiv.org/html/2605.27761v1)
- Version read: arXiv:2605.27761v1
- Category: real devices / closed-source apps · guideline-based VLM evaluation
- Compiled: 2026-12-06

## Summary

It proposes 350 tasks on 94 everyday commercial Android apps, together with the GRADE evaluator. In an environment where the internal database cannot be read, completion and the location of failure are judged from the screen trajectory and from explicit guidelines.

## Motivation

A controlled setting of open-source utility apps differs from real shopping, booking, and content creation. Judging from the last screen alone, or from an ambiguous instruction alone, misses important intermediate conditions and boundary violations.

## Problem

While allowing several correct paths, required operations, output quality, and prohibited actions are verified from evidence that can be observed from outside the app.

## Challenges

There is no access to internal state, and visual evidence appears only briefly. During latency the target moves, history produces repeated loops, and the agent prompt can interfere with the base VLM's visual judgment.

## Solutions

Per-task guidelines are divided into operational obligations, output quality, and negative constraints. GRADE's evidence layer accumulates facts, targets, comparison state, and blockers from the screen and from available metadata, and the verdict layer judges the three criteria and any conflicts among them. Real devices, test accounts, and APKs and initial state are managed.

## Evaluation

Against Section 4 and Tables 2–5, the protocol is **pass@1, at most 60 steps and 40 minutes**, and a human monitor intervenes only for unexpected device states. Gemini 3 Flash reaches a success rate of **62.0%**, and the best GUI-specialized model, UI-TARS-1.5, reaches 42.3%. On 879 sessions corrected by humans, GRADE accuracy rises from 84.76% with evidence only to **87.37%** overall. Task success rate and evaluator accuracy are kept distinct. Variance across multiple seeds is not reported, and because the apps change, the result is a snapshot at the time of evaluation.

Project connection: the benchmark supplies concrete cases of stale observation, memory loops, and evidence of completion. GRADE is also not a complete oracle for hidden task state.
