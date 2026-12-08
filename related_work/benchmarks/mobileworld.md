# MobileWorld — Benchmarking Autonomous Mobile Agents in Agent-User Interactive and MCP-Augmented Environments

- Source: [paper](https://arxiv.org/html/2512.19432v3)
- Version read: arXiv:2512.19432v3
- Category: live Android · long tasks / multiple apps · user / MCP
- Compiled: 2026-12-06

## Summary

Across 201 tasks on 20 apps, it includes GUI-only operation, user clarification, and joint use of MCP. Self-hosted apps and backends are controlled so that complex tasks can be verified from state.

## Motivation

A high score on short, fully specified instructions and a limited set of apps does not guarantee the ability to handle the ambiguity, long procedures, and use of external information of real use.

## Problem

It evaluates the ability to carry out goals across several apps, to ask the user for missing information, and to combine external tools with GUI actions.

## Challenges

The difficulties include authentication and opaque backends of commercial apps, context overflow from long tool responses, forgetting items that have already been handled, and incorrect reasoning about time and place.

## Solutions

Production-grade open-source replacement apps, such as Mattermost, are set up together with a Docker AVD and backend. `ask_user` and `mcp_call` are added to the standard GUI actions, and an LLM user simulator that holds the missing information is included. Verification is per task and covers answers, the database, local files, and callbacks. The planner–executor baseline combines a general VLM planner with the UI-Ins-7B grounder.

## Evaluation

Against Sections 3–4 and Tables 6–7, at a maximum of **50 steps** the best framework reaches **51.7%** and the best end-to-end model reaches **20.9%**. Because user and MCP tasks that a given model does not support are excluded or handled separately, the compatible-task scope and the full denominator must both be checked. The reported averages of 27.8 steps, and of 14.3 steps on AndroidWorld, are the operating conditions of the GPT-5 framework. The state-verification channel is kept separate from the agent's actual observations and tool privileges.

Project connection: user knowledge and external-tool information that do not appear in the GUI trace can be separated, on another axis, from execution-stack signals.
