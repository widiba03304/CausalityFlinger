# SUGILITE: Creating Multimodal Smartphone Automation by Demonstration

- Source: [full paper](https://www.cs.cmu.edu/~NatProg/papers/p6038-li-Sugilite-CHI2017.pdf)
- Version read: CHI 2017 published paper
- Category: demonstration-based automation·accessibility events
- Compiled: 2026-12-06

## Summary

A system that links a user's spoken instruction with one demonstration of operating an app, and from that link builds a script that can be run again. It is an important point of comparison for mobile automation from before large language models, and it shows concretely how Android accessibility information is used.

## Motivation

The aim is to fill the gap left by personal assistants limited to commands that a developer provided, and by automation code that ordinary users find hard to write. It lets a user run again, by voice, the repetitive tasks they taught the system themselves.

## Problem

The user's intent, and parameters that can change, must be identified, and the script must also run on different screen content, in place of replaying the demonstration's fixed coordinates unchanged.

## Challenges

Buttons that share the same text, items that move dynamically, generalization across multi-step menus, and the gap between natural language and the actual input string are the problems. When the meaning is hard to settle automatically, the user must be able to correct it.

## Solutions

An AccessibilityService records click, text-change, and window and content-change events, together with each node's text, content description, view id, bounds, and parent and child features. Features that uniquely identify a target are chosen by heuristics, and the user chooses when the choice is unclear. Parameters are extracted by aligning the command with the values that were operated on, and generalization uses parallel nodes and script branches. Because screen-change events drive execution, this is prior work that examines temporal signals beyond the static view hierarchy used in this project.

## Evaluation

The system implementation and the EVALUATION section were reviewed. After a tutorial, 19 participants produced 76 scripts for 4 tasks, and 65 of them (85.5%) executed as intended. This is the execution success rate of scripts a person created by demonstration, not the success rate of an autonomous agent on new instructions. Paid orders and similar actions were stopped before the final submission. The evaluation concentrates on straight-line scripts, so it is not a result that verified complex error recovery and branching as a whole.
