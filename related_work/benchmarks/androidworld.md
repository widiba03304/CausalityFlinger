# AndroidWorld — A Dynamic Benchmarking Environment for Autonomous Agents

- Source: [paper](https://arxiv.org/html/2405.14573v5)
- Version read: arXiv:2405.14573v5
- Category: live Android emulator · parameterized tasks · state-based evaluation
- Compiled: 2026-12-06

## Summary

It runs 116 tasks across 20 real apps in an Android environment and judges the outcome from the database, files, settings, and similar state. Task parameters can be varied by seed, which supports evaluation beyond a fixed sentence and a fixed initial state.

## Motivation

Comparing only against recorded action labels penalizes another correct path and recovery from an error. Real apps do not provide a reward, so reproducible initialization and a trustworthy check of the goal are needed.

## Problem

The result of carrying out a natural-language goal on real Android is judged automatically, and the evaluator is designed to stay valid as the task instance changes.

## Challenges

When the app, the visuals, or the initial data change, evaluation based on UI strings breaks. Asynchronous observation and action, precise gestures, memory across apps, and changes in difficulty with the seed all have to be handled.

## Solutions

An Android 13 Pixel 6 emulator and the app versions are fixed, and each task implements setup, is_successful, and teardown. The environment provides screenshots and accessibility elements, together with actions such as gestures, text, and navigation, and verification is mainly from internal state. Tasks are synthesized so that partial reward is supported, and MobileMiniWoB++ inside an Android WebView is integrated as well. M3A, a text variant, and SeeAct are built as baselines.

## Evaluation

Against Sections 4–5 and Table 3, the best agent's AndroidWorld success rate is reported as **30.6%**, and human performance as 80.0%. The protocol uses seed 30 and temperature 0, with a per-task budget that is usually twice the number of human steps. Success rates of accessibility-based M3A on three seeds are 27.6%, 26.3%, and 33.2%. The 92 supported MobileMiniWoB++ tasks are kept distinct from the paper's evaluation subset of 62 tasks. The privilege to verify the internal database must be separated from the agent's observation privilege.

Project connection: this is the main execution environment for information ablations. If the OS is replaced with an instrumented AOSP build, results must be reported on a track separate from the official environment.
