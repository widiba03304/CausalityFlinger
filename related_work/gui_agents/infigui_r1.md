# InfiGUI-R1: Advancing Multimodal GUI Agents from Reactive Actors to Deliberative Reasoners

- Source: [full paper](https://arxiv.org/html/2504.14239v1)
- Version read: arXiv:2504.14239v1
- Category: reasoning distillation·subgoal reward·error-recovery RL
- Compiled: 2026-12-06

## Summary

Through a two-stage training procedure called Actor2Reasoner, it injects spatial reasoning into Qwen2.5-VL-3B and strengthens planning and error recovery.

## Motivation

A small model that maps directly from the screen to an action fails to infer the immediate subgoal, or fails to return after a failure. The aim is to concentrate training on the samples that require reasoning.

## Problem

Perception failures and goal-decomposition failures must be distinguished, and subgoal information used at training time must let the model act from a high-level instruction alone at execution time.

## Challenges

Attaching long reasoning to every failure wastes training resources. A wrong action must not be rewarded, but when part of the plan is correct, useful feedback is also needed.

## Solutions

Samples that are wrong when given only the overall goal, but correct when given the ground-truth subgoal, are selected as reasoning bottlenecks. The teacher's spatial reasoning is trained with SFT, and RLOO rewards format, action, coordinates, and semantic similarity of the subgoal. At prone-to-error steps, cases are constructed that escape an incorrect state and recover. The ground-truth sub-instructions in AndroidControl are supervision used for training.

## Evaluation

§3–4 were reviewed. It uses 10K AndroidControl trajectories, 2K reflection examples, and grounding and general-reasoning data. It reports ScreenSpot 87.5% and ScreenSpot-Pro 35.7%. AndroidControl High and Low SR is an offline metric for matching the action on a given screen, not the success rate of long-horizon tasks on a real device. The RL also uses many rewards that compare against a reference action or box, so describing it as having learned whole tasks by direct trial and error on Android would be inaccurate.
