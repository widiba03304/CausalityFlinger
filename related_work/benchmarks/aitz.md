# AitZ — Android in the Zoo: Chain-of-Action-Thought for GUI Agents

- Source: [paper](https://arxiv.org/html/2403.02713v2)
- Version read: arXiv:2403.02713v2
- Category: static Android demonstrations · semantic annotation of screen, action, and outcome
- Compiled: 2026-12-06

## Summary

A dataset of 2,504 episodes and 18,643 screen–action pairs that cleans AITW and attaches CoAT annotations of screen description, action reasoning, action description, and action result.

## Motivation

Coordinates and action type alone make it hard to understand the meaning of the previous action and progress toward the goal. The work checks whether describing intermediate state and outcome explicitly lets even a small model judge more consistently.

## Problem

The next action is predicted by connecting the current screen, the goal, and the meaning of previous actions. The contributions of plain history, of an explicit description of state and outcome, and of reasoning that is learned in the output are separated.

## Challenges

Repeated instructions and incorrect demonstrations in AITW, together with differences across models in resolution and training data, make comparison difficult. Supplying an annotation generated from the gold action and from future screens as if it were information obtained directly at execution time leaks information.

## Solutions

The data use balanced sampling by instruction and successful demonstrations confirmed by a person. GPT-4V generates Screen Description, Action Think, Next Action Description, and Action Result, and experts revise them. An ablation places the screen description and the previous result in the input, and places the current reasoning and the action description under output supervision. The split is 1,998 training episodes and 506 test episodes.

## Evaluation

Against Sections 4–5 and Tables 4–6, zero-shot CogAgent's total action match rises from **44.52 to 53.28**, and AUTO-UI fine-tuning rises from **34.46 to 47.69**. Goal Progress measures relative progress up to the first error; it is not a live goal-completion rate. The result of the previous action helps the termination judgment and the consistency of the history, and adding every description is not always beneficial. An experiment that feeds the current Action Think directly into the model input is kept distinct from an experiment that trains the model to emit it.

Project connection: direct prior work on summarizing the result after an action. It matters for comparing a description produced by comparing screens with an execution fact observed by the OS.
