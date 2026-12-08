# AutoDroid-V2: Boosting SLM-based GUI Agents via Code Generation

- Source: [full paper](https://arxiv.org/html/2412.18116v3)
- Version read: arXiv:2412.18116v3
- Category: app documents·SLM·multi-step code execution
- Compiled: 2026-12-06

## Summary

Using app documents, it has a local small language model generate a script for the whole task instead of an action at every step. An interpreter that carries dependency information operates the actual GUI.

## Motivation

Per-step inference with an on-device model is slow and expensive. The aim is to build static app knowledge in advance and reuse it, so that the number of inference calls for a mobile task goes down.

## Problem

Accurate app documents and executable code must be produced that can handle a dynamic UI even when a real-time observation is not sent to the model on every step.

## Challenges

Attributes that identify a UI element change, and reaching a menu has preconditions. Synthetic code can fail in actual execution even when it is syntactically correct, and a document that is too long increases latency.

## Solutions

Exploration traces are merged by similarity of function and of layout, and each UI element's name, function, effect, XPath priority, and dependencies before and after it are recorded in an ETG. Task–script pairs are synthesized from subgraphs, selected with sandbox validation and tree search, and used to SFT a Llama-family SLM. At runtime, backward dependencies fill in paths that were missed, and the key-value cache of the static prompt is reused.

## Evaluation

§3–4 and Table 2 were reviewed. The evaluation uses 158 DroidTask tasks and 68 tasks from an executable subset of AITW. On DroidTask, the tuned 8B model reaches 54.4%, and step-wise AutoDroid reaches 43.9%. Under the Snapdragon condition, LLM inference latency per task falls from 669.2 seconds to 46.3 seconds, but that is not the same metric as total GUI execution time. Judgment on DroidTask is defined by whether the reference actions are a subsequence of the execution trajectory, and judgment on the AITW subset by LlamaTouch essential states. The cost of app documents, exploration, and synthetic training must be considered separately.
