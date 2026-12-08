# LlamaTouch — A Faithful and Scalable Testbed for Mobile UI Task Automation

- Source: [paper](https://arxiv.org/html/2404.16054v2)
- Version read: arXiv:2404.16054v2
- Category: live execution · essential-state annotation · evaluator
- Compiled: 2026-12-06

## Summary

A testbed that checks whether an agent's execution passed the essential app and system states specified by a person. It provides 496 tasks across 57 apps and four agents, and it loosens the constraint that the reference actions must be followed exactly.

## Motivation

Matching against a single correct action sequence judges another correct path, and recovery from an error, as failures. Human judgment has problems of cost and reproducibility, so automatic evaluation centered on state is needed.

## Problem

The essential outcome of a task is verified accurately while dynamic screen content and differences in execution path are allowed. Agent ability and evaluator accuracy are treated as different measurements.

## Challenges

Similarity over the whole screen misses a one-character difference in important text, and exact screenshot comparison is fragile under dynamic content. Annotation of essential states can also demand a particular path too strictly, and UI that has no view hierarchy is hard to handle.

## Solutions

AgentEnv records the screenshot, the view hierarchy, the activity, the action, and some system state. Annotators specify essential states as screen-level and element-level primitives, and fuzzy matching of screens and text is applied hierarchically together with exact matching of components, actions, and system state. Of the tasks, 102 come from AITW and 394 are newly constructed.

## Evaluation

Against Sections 4–6 and Tables 6–10, execution runs on an Android 12 emulator and, when needed, on an Android 14 Pixel 5. Human judgment is the ground truth, and because the share of successes across all tasks is low, an action-match evaluator can also show a seemingly high accuracy. **On the subset of executions that humans judged successful, LlamaTouch's average judgment accuracy is about 79%**, a different figure from overall evaluator accuracy. AppAgent was compared without prior exploration of documents. Dependence on the view hierarchy, and path bias in the annotation, are limitations.

Project connection: even if evidence of input and frames is added to a trace, the actual task outcome and the accuracy of the judge must still be verified separately.
