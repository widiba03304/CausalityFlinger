# AutoGLM: Autonomous Foundation Agents for GUIs

- Source: [full paper](https://arxiv.org/html/2411.00820v1)
- Version read: arXiv:2411.00820v1
- Category: planning–grounding separation·curriculum RL
- Compiled: 2026-12-06

## Summary

A technical report that sets out design principles for a foundation agent that uses the Web and Android. It separates planning from grounding with a natural-language intermediate action representation, and proposes self-evolving online curriculum RL.

## Motivation

General models are weak at long-horizon planning and at precise element identification at the same time, and imitating only successful demonstrations leaves too little experience of recovering from failure states.

## Problem

Grounding data must be scaled independently, and a task, reward, and training procedure must be constructed that can improve the policy from real interaction.

## Challenges

The cost of sampling online environments, a shortage of tasks at an appropriate difficulty, policy drift as the curriculum changes, and a reward model that judges open-ended goals are the problems.

## Solutions

The planner outputs an intermediate description, such as "the Submit button at the lower right," instead of coordinates, and a specialist grounder finds the coordinates. WebRL rewrites failed instructions and updates the curriculum with critic filtering, a KL constraint, and confidence-based replay. These RL details are explained mainly for the web environment, so the Android training setup must not be assumed to be identical in every respect.

## Evaluation

§2–3 were reviewed. It reports AndroidLab SR of 36.2% and a separate human evaluation of frequent tasks on seven Chinese apps. The practical-task figure of about 89.7% uses instructions, apps, devices, and judgment conditions that differ from AndroidLab. The mere fact that the physical-device experiments use an AccessibilityService implementation is not enough to conclude that the model observed the full accessibility tree. As an early report, the published scope of the data, training, and evaluation details is limited, and the later AutoGLM-Phone must also be distinguished from the original model.
